"""P10-T3: image sanitising (OCR masking via a fake backend, metadata removal)."""

import hashlib
import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image, PngImagePlugin

from domains.attachments import redaction
from domains.attachments.models import Attachment
from domains.attachments.redaction import OcrUnavailable, OcrWord, sensitive_spans
from domains.issues.models import Issue, IssueStatus

from .conftest import client_for

pytestmark = pytest.mark.django_db

CARD = "4111 1111 1111 1111"
SIZE = (1200, 200)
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
        title="Synthetic P10-T3 issue",
        reference="SR-P10-T3",
    )


def card_words():
    words = [OcrWord("card", 10, 20, 40, 14, LINE)]
    for index in range(4):
        words.append(OcrWord("4111" if index == 0 else "1111", 60 + index * 45, 20, 40, 14, LINE))
    words.append(OcrWord("blocked", 250, 20, 60, 14, LINE))
    return words


@pytest.fixture
def fake_ocr(monkeypatch):
    monkeypatch.setattr(redaction, "OCR_BACKEND", lambda image: card_words())


def image_bytes(fmt="PNG", **save):
    out = io.BytesIO()
    Image.new("RGB", SIZE, (255, 255, 255)).save(out, format=fmt, **save)
    return out.getvalue()


def upload(issue, user, name, data):
    return client_for(user).post(
        f"/api/issues/{issue.pk}/attachments/",
        {"file": SimpleUploadedFile(name, data)},
        format="multipart",
    )


def stored_bytes(response):
    return Attachment.objects.get(pk=response.json()["id"]).file.read()


def test_sensitive_spans_categories():
    text = f"card {CARD} blocked"
    spans = sensitive_spans(text)
    assert [s[2] for s in spans] == ["card"]
    assert text[spans[0][0] : spans[0][1]].replace(" ", "") == CARD.replace(" ", "")
    assert [s[2] for s in sensitive_spans("OTP 123456")] == ["otp"]
    assert [s[2] for s in sensitive_spans("mail me at a.b@example.test now")] == ["email"]
    bangla = "NID: " + "১২৩৪৫৬৭৮৯০১২৩"
    assert [s[2] for s in sensitive_spans(bangla)] == ["nid"]
    assert sensitive_spans("nothing to see here") == []


def test_find_boxes_multiline_otp():
    words = [
        OcrWord("OTP:", 5, 5, 30, 10, (1, 1, 1, 1)),
        OcrWord("123456", 5, 30, 50, 10, (1, 1, 2, 1)),
    ]
    boxes = redaction.find_boxes(words, 100, 100)
    assert [b.category for b in boxes] == ["otp"]
    assert boxes[0].top == 28


def test_png_upload_blacks_out_box_only(issue, officer_a, fake_ocr):
    response = upload(issue, officer_a, "shot.png", image_bytes())
    assert response.status_code == 201, response.content
    body = response.json()
    assert body["auto_redacted_count"] == 4
    assert body["ocr_status"] == "DONE"
    data = stored_bytes(response)
    assert body["sha256"] == hashlib.sha256(data).hexdigest()
    assert body["size"] == len(data)
    image = Image.open(io.BytesIO(data)).convert("RGB")
    assert image.getpixel((100, 27)) == (0, 0, 0)
    assert image.getpixel((200, 27)) == (0, 0, 0)
    assert image.getpixel((20, 27)) == (255, 255, 255)  # "card" keyword not hidden
    assert image.getpixel((280, 27)) == (255, 255, 255)  # "blocked" not hidden
    assert image.getpixel((100, 100)) == (255, 255, 255)


def test_jpeg_exif_removed(issue, officer_a, fake_ocr):
    exif = Image.Exif()
    exif[0x010F] = "SyntheticMake"
    exif[0x0110] = "SyntheticModel"
    exif.get_ifd(0x8825)[1] = "N"
    exif.get_ifd(0x8825)[2] = (23.0, 45.0, 0.0)
    source = image_bytes("JPEG", exif=exif)
    assert len(Image.open(io.BytesIO(source)).getexif()) > 0
    response = upload(issue, officer_a, "photo.jpg", source)
    assert response.status_code == 201, response.content
    data = stored_bytes(response)
    image = Image.open(io.BytesIO(data))
    assert image.format == "JPEG"
    assert len(image.getexif()) == 0
    assert b"SyntheticMake" not in data and b"Exif" not in data


def test_png_text_chunks_removed(issue, officer_a, fake_ocr):
    info = PngImagePlugin.PngInfo()
    info.add_text("Author", "SyntheticAuthor")
    info.add_itxt("Comment", "SyntheticComment")
    source = image_bytes("PNG", pnginfo=info)
    assert b"tEXt" in source
    response = upload(issue, officer_a, "shot.png", source)
    data = stored_bytes(response)
    assert b"tEXt" not in data and b"iTXt" not in data and b"SyntheticAuthor" not in data


def test_ocr_unavailable_still_strips(issue, officer_a, monkeypatch):
    def broken(_image):
        raise OcrUnavailable

    monkeypatch.setattr(redaction, "OCR_BACKEND", broken)
    info = PngImagePlugin.PngInfo()
    info.add_text("Author", "SyntheticAuthor")
    response = upload(issue, officer_a, "shot.png", image_bytes("PNG", pnginfo=info))
    assert response.status_code == 201
    assert response.json()["ocr_status"] == "UNAVAILABLE"
    assert response.json()["auto_redacted_count"] == 0
    assert b"SyntheticAuthor" not in stored_bytes(response)


def test_corrupt_image_rejected(issue, officer_a, fake_ocr):
    response = upload(issue, officer_a, "bad.png", b"\x89PNG\r\n\x1a\n" + b"garbage" * 10)
    assert response.status_code == 400
    assert Attachment.objects.count() == 0


def test_preview_returns_boxes_without_text_or_storage(issue, officer_a, fake_ocr, tmp_path):
    response = client_for(officer_a).post(
        "/api/attachments/redaction-preview/",
        {"file": SimpleUploadedFile("shot.png", image_bytes())},
        format="multipart",
    )
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["hidden_count"] == 4
    assert body["ocr_status"] == "DONE"
    assert body["notice"] == "We hid 4 items — check before sending."
    assert {b["category"] for b in body["boxes"]} == {"card"}
    assert (body["width"], body["height"]) == SIZE
    raw = response.content.decode()
    assert "4111" not in raw and "1111" not in raw
    assert Attachment.objects.count() == 0
    assert not any(p.is_file() for p in tmp_path.rglob("*"))


def test_preview_notices(officer_a, monkeypatch):
    monkeypatch.setattr(redaction, "OCR_BACKEND", lambda image: [])
    url = "/api/attachments/redaction-preview/"
    files = {"file": SimpleUploadedFile("shot.png", image_bytes())}
    body = client_for(officer_a).post(url, files, format="multipart").json()
    assert body["notice"] == "We found nothing to hide automatically — check before sending."

    def broken(_image):
        raise OcrUnavailable

    monkeypatch.setattr(redaction, "OCR_BACKEND", broken)
    files = {"file": SimpleUploadedFile("shot.png", image_bytes())}
    body = client_for(officer_a).post(url, files, format="multipart").json()
    assert body["ocr_status"] == "UNAVAILABLE"
    assert body["notice"].startswith("Automatic check unavailable")


def test_preview_unauthenticated_rejected():
    response = client_for().post(
        "/api/attachments/redaction-preview/",
        {"file": SimpleUploadedFile("shot.png", image_bytes())},
        format="multipart",
    )
    assert response.status_code in (401, 403)


def test_preview_non_image_not_applicable(officer_a):
    response = client_for(officer_a).post(
        "/api/attachments/redaction-preview/",
        {"file": SimpleUploadedFile("notes.txt", b"hello")},
        format="multipart",
    )
    assert response.status_code == 200
    body = response.json()
    assert body["ocr_status"] == "NOT_APPLICABLE"
    assert body["hidden_count"] == 0 and body["boxes"] == []


def test_cross_bank_upload_is_404(issue, officer_b, fake_ocr):
    response = upload(issue, officer_b, "shot.png", image_bytes())
    assert response.status_code == 404
    assert Attachment.objects.count() == 0


def test_small_image_ocr_upscaled_and_boxes_scaled_back(monkeypatch):
    seen = []

    def backend(image):
        seen.append(image.size)
        return [OcrWord("OTP", 20, 20, 40, 20, LINE), OcrWord("123456", 80, 20, 100, 20, LINE)]

    monkeypatch.setattr(redaction, "OCR_BACKEND", backend)
    out = io.BytesIO()
    Image.new("RGB", (300, 100), (255, 255, 255)).save(out, format="PNG")
    result = redaction.sanitize_image(out.getvalue(), ".png")
    assert seen == [(600, 200)]
    assert result.hidden_count == 1
    assert result.boxes[0].left == 39 and result.boxes[0].category == "otp"
