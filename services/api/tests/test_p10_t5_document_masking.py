"""P10-T5: masking inside PDF, DOCX and XLSX attachments, OCR for scans, metadata removal."""

import hashlib
import io
import re
from zipfile import ZipFile

import pypdfium2 as pdfium
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image, ImageDraw

from domains.attachments import redaction
from domains.attachments.documents import sanitize_document
from domains.attachments.models import Attachment
from domains.attachments.redaction import OcrUnavailable, OcrWord
from domains.issues.models import Issue, IssueStatus

from .conftest import client_for

pytestmark = pytest.mark.django_db

CARD = "4111 1111 1111 1111"
DIGITS = "4111111111111111"
LINE = (1, 1, 1, 1)


@pytest.fixture(autouse=True)
def media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


@pytest.fixture
def issue(bank_a, officer_a):
    return Issue.objects.create(
        organization=bank_a,
        created_by=officer_a,
        submitted_by=officer_a,
        status=IssueStatus.SUBMITTED,
        title="Synthetic P10-T5 issue",
        reference="SR-P10-T5",
    )


def post(issue, user, name, data):
    return client_for(user).post(
        f"/api/issues/{issue.pk}/attachments/",
        {"file": SimpleUploadedFile(name, data)},
        format="multipart",
    )


def stored(response):
    return Attachment.objects.get(pk=response.json()["id"]).file.read()


def zip_text(data):
    with ZipFile(io.BytesIO(data)) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def make_docx():
    import docx

    document = docx.Document()
    document.core_properties.author = "Real Person"
    document.core_properties.last_modified_by = "Other Person"
    document.add_paragraph(f"Customer card {CARD} was blocked")
    table = document.add_table(rows=1, cols=1)
    table.cell(0, 0).text = f"Card in table {CARD}"
    document.sections[0].header.paragraphs[0].text = f"Header {CARD}"
    document.add_paragraph("Nothing here")
    out = io.BytesIO()
    document.save(out)
    # add custom.xml and Company in app.xml
    source = zip_text(out.getvalue())
    target = io.BytesIO()
    with ZipFile(target, "w") as archive:
        for name, content in source.items():
            if name == "docProps/app.xml":
                continue
            if name == "[Content_Types].xml":
                content = content.replace(
                    b"</Types>",
                    b'<Override PartName="/docProps/custom.xml" ContentType="application/'
                    b'vnd.openxmlformats-officedocument.custom-properties+xml"/></Types>',
                )
            if name == "_rels/.rels":
                content = content.replace(
                    b"</Relationships>",
                    b'<Relationship Id="rIdC" Type="http://schemas.openxmlformats.org/officeDocument/'
                    b'2006/relationships/custom-properties" Target="docProps/custom.xml"/>'
                    b"</Relationships>",
                )
            archive.writestr(name, content)
        archive.writestr("docProps/custom.xml", b"<Properties>SecretCustom</Properties>")
        archive.writestr(
            "docProps/app.xml",
            b'<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/'
            b'extended-properties"><Company>Real Bank</Company><Pages>1</Pages></Properties>',
        )
    return target.getvalue()


def make_xlsx():
    import openpyxl

    book = openpyxl.Workbook()
    book.properties.creator = "Real Person"
    book.properties.lastModifiedBy = "Other Person"
    sheet = book.active
    sheet["A1"] = f"card {CARD}"
    sheet["A2"] = int(DIGITS)
    sheet["A3"] = "harmless"
    sheet["A4"] = 42
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def make_pdf(text, info=""):
    stream = f"BT /F1 18 Tf 50 700 Td ({text}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    if info:
        objects.append(info.encode())
    body = b"%PDF-1.4\n"
    offsets = []
    for number, obj in enumerate(objects, 1):
        offsets.append(len(body))
        body += b"%d 0 obj\n" % number + obj + b"\nendobj\n"
    xref = len(body)
    body += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    for offset in offsets:
        body += b"%010d 00000 n \n" % offset
    trailer = f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R"
    if info:
        trailer += f" /Info {len(objects)} 0 R"
    body += trailer.encode() + b" >>\nstartxref\n%d\n%%%%EOF\n" % xref
    return body


def pdf_texts(data):
    pdf = pdfium.PdfDocument(data)
    return [pdf[i].get_textpage().get_text_range() for i in range(len(pdf))]


def scan_pdf():
    image = Image.new("RGB", (800, 300), "white")
    ImageDraw.Draw(image).text((20, 20), "scan", fill="black")
    out = io.BytesIO()
    image.save(out, "PDF", resolution=72)
    return out.getvalue()


def test_docx_masked_everywhere_and_metadata_removed():
    result = sanitize_document(make_docx(), ".docx")
    assert result.hidden_count == 3
    parts = zip_text(result.data)
    for name, content in parts.items():
        assert DIGITS.encode() not in content.replace(b" ", b""), name
        assert b"4111" not in content, name
    assert b"Real Person" not in parts["docProps/core.xml"]
    assert b"Other Person" not in parts["docProps/core.xml"]
    assert "docProps/custom.xml" not in parts
    assert b"custom.xml" not in parts["[Content_Types].xml"]
    assert b"custom.xml" not in parts["_rels/.rels"]
    assert b"Real Bank" not in parts["docProps/app.xml"]
    assert b"Nothing here" in parts["word/document.xml"]


def test_xlsx_masks_text_and_number_cells():
    import openpyxl

    result = sanitize_document(make_xlsx(), ".xlsx")
    assert result.hidden_count == 2
    parts = zip_text(result.data)
    assert all(DIGITS.encode() not in c.replace(b" ", b"") for c in parts.values())
    assert b"Real Person" not in parts["docProps/core.xml"]
    assert b"Other Person" not in parts["docProps/core.xml"]
    sheet = openpyxl.load_workbook(io.BytesIO(result.data)).active
    assert sheet["A3"].value == "harmless"
    assert sheet["A4"].value == 42
    assert "REDACTED" in str(sheet["A2"].value)


def test_text_pdf_with_card_becomes_image_only():
    result = sanitize_document(make_pdf(f"Card {CARD} end"), ".pdf")
    assert result.hidden_count >= 1
    assert result.ocr_status == "NOT_APPLICABLE"
    assert all(not t.strip() for t in pdf_texts(result.data))
    assert b"4111" not in result.data


def test_clean_pdf_keeps_text_but_loses_metadata():
    source = make_pdf("Hello world", "<< /Author (Real Person) /Producer (SyntheticProducer) >>")
    assert b"Real Person" in source
    result = sanitize_document(source, ".pdf")
    assert result.hidden_count == 0
    assert "Hello world" in pdf_texts(result.data)[0]
    assert b"Real Person" not in result.data
    assert b"SyntheticProducer" not in result.data


def test_scanned_pdf_uses_ocr(monkeypatch):
    words = [OcrWord("card", 10, 20, 40, 14, LINE)]
    words += [
        OcrWord(w, 60 + i * 45, 20, 40, 14, LINE) for i, w in enumerate(["4111"] + ["1111"] * 3)
    ]
    monkeypatch.setattr(redaction, "OCR_BACKEND", lambda image: words)
    result = sanitize_document(scan_pdf(), ".pdf")
    assert result.ocr_status == "DONE"
    assert result.hidden_count >= 1


def test_scanned_pdf_ocr_unavailable_still_uploads(monkeypatch, issue, officer_a):
    def broken(image):
        raise OcrUnavailable

    monkeypatch.setattr(redaction, "OCR_BACKEND", broken)
    response = post(issue, officer_a, "scan.pdf", scan_pdf())
    assert response.status_code == 201, response.content
    assert response.json()["ocr_status"] == "UNAVAILABLE"


def test_encrypted_pdf_rejected(issue, officer_a):
    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(make_pdf("secret"))))
    writer.encrypt("pw")
    out = io.BytesIO()
    writer.write(out)
    response = post(issue, officer_a, "locked.pdf", out.getvalue())
    assert response.status_code == 400
    assert "Encrypted" in str(response.json())
    assert Attachment.objects.count() == 0


def test_corrupt_docx_rejected_and_nothing_stored(issue, officer_a):
    response = post(issue, officer_a, "bad.docx", b"PK" + b"garbage" * 20)
    assert response.status_code == 400
    assert Attachment.objects.count() == 0


def test_unparseable_document_is_rejected_not_stored_unchecked(issue, officer_a):
    # Owner decision 2026-12-04: fail closed. A document that cannot be read cannot be
    # checked, so it is rejected instead of being stored unmasked.
    response = post(issue, officer_a, "odd.pdf", b"%PDF-1.4 not really a pdf")
    assert response.status_code == 400, response.content
    assert "could not open this document" in str(response.json())
    assert Attachment.objects.count() == 0


def test_upload_stores_sanitised_bytes_and_preview_stores_nothing(issue, officer_a):
    source = make_docx()
    preview = client_for(officer_a).post(
        "/api/attachments/redaction-preview/",
        {"file": SimpleUploadedFile("a.docx", source)},
        format="multipart",
    )
    assert preview.status_code == 200, preview.content
    body = preview.json()
    assert body["hidden_count"] == 3
    assert body["boxes"] == []
    assert body["notice"] == "We hid 3 items in this document — check before sending."
    assert Attachment.objects.count() == 0
    response = post(issue, officer_a, "a.docx", source)
    assert response.status_code == 201, response.content
    data = stored(response)
    assert response.json()["sha256"] == hashlib.sha256(data).hexdigest()
    assert response.json()["auto_redacted_count"] == 3
    assert not re.search(rb"4111", b"".join(zip_text(data).values()))


def test_cross_bank_upload_is_404(issue, officer_b):
    assert post(issue, officer_b, "a.xlsx", make_xlsx()).status_code == 404
    assert Attachment.objects.count() == 0
