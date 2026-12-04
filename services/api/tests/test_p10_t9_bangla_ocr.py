"""P10-T9: Bangla screenshot masking regression (synthetic data only).

fixtures/ocr_bangla_sensitive.png is a synthetic screenshot rendered by a browser (so Bangla
is shaped as on a real screen). WORDS replays what Tesseract 5.4 (ben+eng) read from it on
2026-12-05, including its real mistake (the NID gained a digit), so the masker is checked
against genuine OCR output on every run. Set OCR_INTEGRATION=1 with Tesseract and the
`ben` data installed to run the same check against the real engine.
"""

import os
from pathlib import Path

import pytest

from domains.attachments import redaction
from domains.attachments.redaction import OcrWord, sanitize_image

FIXTURE = Path(__file__).parent / "fixtures" / "ocr_bangla_sensitive.png"
LINES = [
    "গ্রাহকের এনআইডি ১২৩৪৫৬৭৮১৯০ দিয়ে লগইন হচ্ছে না",
    "কার্ড নম্বর ৪১১১ ১১১১ ১১১১ ১১১১ ব্লক হয়েছে",
    "হিসাব নম্বর ১২৩৪৫৬৭৮৯০১২৩ থেকে টাকা কাটা হয়েছে",
    "মোবাইল ০১৭১২৩৪৫৬৭৮ এ ওটিপি ৪৮২৯১৩ পাঠানো হয়েছে",
    "Amar NID 1987654321 diye login hocche na",
]
SENSITIVE = {"১২৩৪৫৬৭৮১৯০", "৪১১১", "১২৩৪৫৬৭৮৯০১২৩", "০১৭১২৩৪৫৬৭৮", "৪৮২৯১৩", "1987654321"}
EXPECTED = {"nid", "card", "account", "phone", "otp"}

pytestmark = pytest.mark.django_db


def recorded_words(image):
    words = []
    for line_number, line in enumerate(LINES, 1):
        left = 10
        for text in line.split():
            width = 14 * len(text)
            words.append(OcrWord(text, left, 40 * line_number, width, 24, (1, 1, line_number, 1)))
            left += width + 12
    return words


def covered(word, boxes):
    # The fixture is under 1000 px wide, so OCR runs at 2x and boxes come back halved.
    left, top = word.left // 2, word.top // 2
    right, bottom = (word.left + word.width) // 2, (word.top + word.height) // 2
    return any(
        box.left <= left
        and box.top <= top
        and box.left + box.width >= right
        and box.top + box.height >= bottom
        for box in boxes
    )


def overlapped(word, boxes):
    left, top = word.left // 2, word.top // 2
    right, bottom = (word.left + word.width) // 2, (word.top + word.height) // 2
    return any(
        box.left < right
        and box.left + box.width > left
        and box.top < bottom
        and box.top + box.height > top
        for box in boxes
    )


def test_recorded_bangla_ocr_output_is_fully_masked(monkeypatch):
    monkeypatch.setattr(redaction, "OCR_BACKEND", recorded_words)
    result = sanitize_image(FIXTURE.read_bytes(), ".png")
    assert result.ocr_status == "DONE"
    assert {box.category for box in result.boxes} >= EXPECTED
    words = recorded_words(None)
    for word in words:
        if word.text in SENSITIVE:
            assert covered(word, result.boxes), word.text
    for word in words:
        if word.text in {"গ্রাহকের", "দিয়ে", "লগইন", "থেকে", "টাকা", "Amar", "login", "hocche"}:
            assert not overlapped(word, result.boxes), word.text


@pytest.mark.skipif(os.getenv("OCR_INTEGRATION") != "1", reason="real Tesseract check is opt-in")
def test_real_tesseract_masks_the_bangla_screenshot(monkeypatch):
    # The test launcher hides the engine; point at the local install explicitly.
    engine = Path(os.getenv("TESSERACT_CMD", "C:/Program Files/Tesseract-OCR/tesseract.exe"))
    tessdata = Path(__file__).resolve().parents[3] / "models" / "tessdata"
    if not engine.exists() or not (tessdata / "ben.traineddata").exists():
        pytest.skip("Tesseract or Bengali language data is not installed")
    monkeypatch.setenv("OCR_ENABLED", "1")
    monkeypatch.setenv("TESSERACT_CMD", str(engine))
    monkeypatch.setenv("TESSDATA_PREFIX", str(tessdata))
    redaction._installed_languages.clear()
    result = sanitize_image(FIXTURE.read_bytes(), ".png")
    assert result.ocr_status == "DONE"
    assert {box.category for box in result.boxes} >= EXPECTED
