"""P10-T7: masking keeps document structure, animated GIFs and OCR language fallback."""

import io
from zipfile import ZipFile

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from domains.accounts.roles import Role
from domains.attachments import redaction
from domains.attachments.documents import sanitize_document
from domains.attachments.models import Attachment
from domains.attachments.redaction import (
    OcrUnavailable,
    OcrWord,
    sanitize_image,
    sensitive_replacements,
)
from domains.issues.models import Issue, IssueStatus, MaskingPattern
from domains.issues.services import mask_sensitive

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
        title="Synthetic P10-T7 issue",
        reference="SR-P10-T7",
    )


def parts(data):
    with ZipFile(io.BytesIO(data)) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def apply(text, edits):
    for start, end, _category, replacement in reversed(edits):
        text = text[:start] + replacement + text[end:]
    return text


@pytest.mark.parametrize(
    "text",
    [
        f"Card {CARD} blocked, OTP 482913 sent to a.person@example.test",
        "Plain text without anything sensitive.",
        "এনআইডি ১২৩৪৫৬৭৮৯০ নম্বর দিয়ে লগইন হচ্ছে না",
        f"two cards {CARD} and {CARD}",
    ],
)
def test_replacements_reproduce_the_masker(text):
    assert apply(text, sensitive_replacements(text)) == mask_sensitive(text)


def test_docx_keeps_run_formatting_and_masks_chart_cache():
    import docx

    document = docx.Document()
    paragraph = document.add_paragraph()
    paragraph.add_run("Bold intro ").bold = True
    paragraph.add_run("card 4111 1111 ")
    paragraph.add_run("1111 1111").italic = True
    paragraph.add_run(" tail").bold = True
    out = io.BytesIO()
    document.save(out)
    source = parts(out.getvalue())
    target = io.BytesIO()
    with ZipFile(target, "w") as archive:
        for name, content in source.items():
            archive.writestr(name, content)
        archive.writestr(
            "word/charts/chart1.xml",
            '<c:chartSpace xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart">'
            f"<c:strCache><c:pt><c:v>card {CARD}</c:v></c:pt></c:strCache>"
            f"<c:numCache><c:pt><c:v>{DIGITS}</c:v></c:pt><c:pt><c:v>42</c:v></c:pt>"
            "</c:numCache></c:chartSpace>",
        )
    result = sanitize_document(target.getvalue(), ".docx")
    assert result.hidden_count == 1
    output = parts(result.data)
    for name, content in output.items():
        assert b"4111" not in content, name
    masked = docx.Document(io.BytesIO(result.data)).paragraphs[0]
    runs = [(run.text, run.bold, run.italic) for run in masked.runs]
    assert runs[0] == ("Bold intro ", True, None)
    assert runs[-1] == (" tail", True, None)
    assert masked.text == "Bold intro card [CARD REDACTED] tail"
    chart = output["word/charts/chart1.xml"]
    assert b"[CARD REDACTED]" in chart and b"<c:v>42</c:v>" in chart


def test_xlsx_keeps_chart_image_and_rich_text_formatting():
    import openpyxl
    from openpyxl.chart import BarChart, Reference
    from openpyxl.drawing.image import Image as SheetImage

    book = openpyxl.Workbook()
    sheet = book.active
    sheet["A1"] = f"card {CARD}"
    sheet["A2"] = int(DIGITS)
    sheet["B1"] = 5
    sheet["B2"] = 7
    sheet.oddHeader.center.text = f"Header card {CARD}"
    chart = BarChart()
    chart.add_data(Reference(sheet, min_col=2, min_row=1, max_row=2))
    sheet.add_chart(chart, "D2")
    picture = io.BytesIO()
    Image.new("RGB", (8, 8), "red").save(picture, "PNG")
    sheet.add_image(SheetImage(picture), "D20")
    out = io.BytesIO()
    book.save(out)

    result = sanitize_document(out.getvalue(), ".xlsx")
    output = parts(result.data)
    assert any(name.startswith("xl/charts/") for name in output)
    assert any(name.startswith("xl/media/") for name in output)
    assert all(DIGITS.encode() not in c.replace(b" ", b"") for c in output.values())
    reopened = openpyxl.load_workbook(io.BytesIO(result.data))
    masked = reopened.active
    assert masked["A1"].value == "card [CARD REDACTED]"
    assert masked["A2"].value == "[CARD REDACTED]"
    assert masked["B2"].value == 7
    assert result.hidden_count == 3  # text cell, number cell, header


def test_xml_entities_are_not_expanded(issue, officer_a):
    import docx

    document = docx.Document()
    document.add_paragraph("hello")
    out = io.BytesIO()
    document.save(out)
    source = parts(out.getvalue())
    evil = (
        b'<?xml version="1.0"?><!DOCTYPE w [<!ENTITY x SYSTEM "file:///C:/Windows/win.ini">]>'
        b'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        b"<w:body><w:p><w:r><w:t>&x;</w:t></w:r></w:p></w:body></w:document>"
    )
    target = io.BytesIO()
    with ZipFile(target, "w") as archive:
        for name, content in source.items():
            archive.writestr(name, evil if name == "word/document.xml" else content)
    response = client_for(officer_a).post(
        f"/api/issues/{issue.pk}/attachments/",
        {"file": SimpleUploadedFile("evil.docx", target.getvalue())},
        format="multipart",
    )
    if response.status_code == 201:
        stored = Attachment.objects.get(pk=response.json()["id"]).file.read()
        assert b"[fonts]" not in parts(stored)["word/document.xml"]
    else:
        assert response.status_code == 400


def test_masking_rules_are_loaded_once_per_document(django_assert_max_num_queries):
    import openpyxl

    MaskingPattern.objects.create(name="Branch", pattern=r"BR-\d{4}", replacement="[BRANCH]")
    book = openpyxl.Workbook()
    sheet = book.active
    for row in range(1, 301):
        sheet.cell(row=row, column=1, value=f"row {row} branch BR-{1000 + row}")
    out = io.BytesIO()
    book.save(out)
    with django_assert_max_num_queries(3):
        result = sanitize_document(out.getvalue(), ".xlsx")
    assert result.hidden_count == 300


def animated_gif(frames=3):
    images = [Image.new("RGB", (200, 60), color) for color in ("white", "yellow", "white")]
    out = io.BytesIO()
    images[0].save(
        out,
        "GIF",
        save_all=True,
        append_images=images[1:frames],
        duration=[120, 80, 200][:frames],
        loop=0,
        comment=b"secret comment",
    )
    return out.getvalue()


def test_animated_gif_keeps_every_frame_and_masks_each(monkeypatch):
    words = [OcrWord("card", 5, 5, 30, 12, LINE)] + [
        OcrWord(word, 40 + i * 35, 5, 30, 12, LINE)
        for i, word in enumerate(["4111", "1111", "1111", "1111"])
    ]
    monkeypatch.setattr(redaction, "OCR_BACKEND", lambda image: words)
    result = sanitize_image(animated_gif(), ".gif")
    assert result.ocr_status == "DONE" and result.hidden_count >= 1
    output = Image.open(io.BytesIO(result.data))
    assert output.n_frames == 3
    assert "comment" not in output.info
    box = result.boxes[0]
    for index in range(3):
        output.seek(index)
        frame = output.convert("RGB")
        assert frame.getpixel((box.left + 2, box.top + 2)) == (0, 0, 0)
        assert frame.getpixel((195, 55)) != (0, 0, 0)


def test_animated_gif_with_too_many_frames_is_rejected(monkeypatch):
    monkeypatch.setattr(redaction, "MAX_GIF_FRAMES", 2)
    with pytest.raises(ValueError):
        sanitize_image(animated_gif(), ".gif")


def test_ocr_uses_installed_languages_only(monkeypatch):
    class FakeTesseract:
        class pytesseract:  # noqa: N801 - mirrors the real module layout
            tesseract_cmd = "fake-tesseract"

        @staticmethod
        def get_languages(config=""):
            return ["eng", "osd"]

    redaction._installed_languages.clear()
    monkeypatch.setenv("OCR_LANGUAGES", "ben+eng")
    assert redaction.ocr_languages(FakeTesseract) == "eng"
    redaction._installed_languages.clear()
    monkeypatch.setenv("OCR_LANGUAGES", "ben")
    with pytest.raises(OcrUnavailable):
        redaction.ocr_languages(FakeTesseract)
    redaction._installed_languages.clear()


def test_ocr_can_be_switched_off(monkeypatch):
    monkeypatch.setenv("OCR_ENABLED", "0")
    with pytest.raises(OcrUnavailable):
        redaction.ocr_words(Image.new("RGB", (10, 10), "white"))


def test_retention_system_actor_is_hidden_and_never_a_real_user(
    admin, bank_a, officer_a, make_user, django_capture_on_commit_callbacks
):
    from datetime import timedelta

    from django.contrib.auth.models import User
    from django.utils import timezone

    from domains.attachments import retention

    closed = Issue.objects.create(
        organization=bank_a,
        created_by=officer_a,
        submitted_by=officer_a,
        status=IssueStatus.CLOSED,
        title="Synthetic closed request",
        reference="SR-P10-T7-R",
        closed_at=timezone.now() - timedelta(days=120),
    )
    Attachment.objects.create(
        issue=closed,
        file=SimpleUploadedFile("note.txt", b"synthetic"),
        original_name="note.txt",
        content_type="text/plain",
        size=9,
        uploaded_by=officer_a,
        quarantine_status="CLEAN",
    )
    with django_capture_on_commit_callbacks(execute=True):
        assert len(retention.purge_expired_attachments()) == 1
    actor = User.objects.get(username=retention.SYSTEM_USERNAME)
    assert not actor.is_active and not actor.has_usable_password()
    listed = client_for(admin).get("/api/admin/users/").json()
    rows = listed["results"] if isinstance(listed, dict) else listed
    assert retention.SYSTEM_USERNAME not in str(rows)

    # A real portal user who takes the reserved name must never receive the attribution.
    User.objects.filter(username=retention.SYSTEM_USERNAME).update(username="system-retention-old")
    make_user(retention.SYSTEM_USERNAME, bank_a, Role.ISSUE_OFFICER)
    with pytest.raises(retention.SystemActorConflict):
        retention._system_actor()
