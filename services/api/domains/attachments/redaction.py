"""Image sanitising: OCR-driven black-box masking and metadata removal.

Detection reuses the existing text masker (built-in rules plus administrator
MaskingPattern rows) by diffing the OCR text against its masked form. Works on
any Pillow image so scanned-PDF pages can reuse it. Automatic detection can
miss items; callers must tell users to check the result.
"""

from __future__ import annotations

import difflib
import io
import logging
import os
from dataclasses import dataclass
from typing import Any

from PIL import Image, ImageDraw, ImageOps, UnidentifiedImageError

logger = logging.getLogger(__name__)

MAX_IMAGE_PIXELS = 40_000_000
BOX_PADDING = 2
OCR_UPSCALE_BELOW = 1000
CATEGORY_MARKERS = (
    ("[CARD REDACTED]", "card"),
    ("[OTP REDACTED]", "otp"),
    ("[ACCOUNT_NUMBER]", "account"),
    ("[PHONE_NUMBER]", "phone"),
    ("[EMAIL]", "email"),
    ("[NID]", "nid"),
)


class OcrUnavailable(Exception):
    """OCR engine or language data is missing or failed."""


@dataclass(frozen=True)
class OcrWord:
    text: str
    left: int
    top: int
    width: int
    height: int
    line: tuple[int, int, int, int]  # block, paragraph, line, page


@dataclass(frozen=True)
class Box:
    left: int
    top: int
    width: int
    height: int
    category: str


@dataclass(frozen=True)
class SanitizeResult:
    data: bytes
    boxes: list[Box]
    hidden_count: int
    ocr_status: str
    width: int
    height: int


def _category(masked: str, start: int, end: int) -> str:
    """Category of the known marker overlapping masked[start:end], else custom."""
    for marker, category in CATEGORY_MARKERS:
        position = masked.find(marker)
        while position != -1:
            if position < end and position + len(marker) > start:
                return category
            position = masked.find(marker, position + 1)
    return "custom"


def sensitive_spans(text: str) -> list[tuple[int, int, str]]:
    """Return merged (start, end, category) ranges the masker would replace."""
    return [(start, end, category) for start, end, category, _ in sensitive_replacements(text)]


def sensitive_replacements(text: str) -> list[tuple[int, int, str, str]]:
    """Return merged (start, end, category, replacement) edits the masker would make.

    Applying every replacement to `text` from the end backwards yields the masked text,
    so callers can splice replacements into the original runs and keep formatting.
    """
    from domains.issues.services import mask_sensitive

    if not text:
        return []
    masked = mask_sensitive(text)
    matcher = difflib.SequenceMatcher(None, text, masked, autojunk=False)
    # (original start, original end, masked start, masked end)
    changes = [
        (i1, i2, j1, j2)
        for tag, i1, i2, j1, j2 in matcher.get_opcodes()
        if tag != "equal" and i2 > i1
    ]
    merged: list[list[int]] = []
    for i1, i2, j1, j2 in changes:
        # The diff may keep stray equal characters inside one replacement, so
        # join changes separated only by whitespace (or nothing).
        if merged and not text[merged[-1][1] : i1].strip():
            merged[-1][1] = i2
            merged[-1][3] = j2
        else:
            merged.append([i1, i2, j1, j2])
    return [(i1, i2, _category(masked, j1, j2), masked[j1:j2]) for i1, i2, j1, j2 in merged]


_installed_languages: dict[str, frozenset[str]] = {}


def ocr_languages(pytesseract: Any) -> str:
    """Requested OCR_LANGUAGES limited to installed traineddata (e.g. eng when ben is missing).

    Partial coverage is better than none: a missing Bengali model must not switch off
    English OCR. Raises OcrUnavailable when none of the requested languages is installed.
    """
    requested = [code for code in os.getenv("OCR_LANGUAGES", "ben+eng").split("+") if code]
    cache_key = f"{pytesseract.pytesseract.tesseract_cmd}|{os.getenv('TESSDATA_PREFIX', '')}"
    if cache_key not in _installed_languages:
        try:
            _installed_languages[cache_key] = frozenset(pytesseract.get_languages(config=""))
        except Exception as exc:
            raise OcrUnavailable from exc
    installed = _installed_languages[cache_key]
    usable = [code for code in requested if code in installed]
    if not usable:
        raise OcrUnavailable("No requested OCR language is installed")
    if len(usable) < len(requested):
        missing = sorted(set(requested) - set(usable))
        logger.warning("OCR language data missing for %s; using %s", missing, usable)
    return "+".join(usable)


def ocr_words(image: Image.Image) -> list[OcrWord]:
    try:
        import pytesseract  # type: ignore[import-untyped]
        from pytesseract import Output
    except ImportError as exc:  # pragma: no cover
        raise OcrUnavailable from exc
    if os.getenv("OCR_ENABLED", "1") != "1":
        raise OcrUnavailable("OCR disabled by configuration")
    command = os.getenv("TESSERACT_CMD")
    if command:
        pytesseract.pytesseract.tesseract_cmd = command
    try:
        data = pytesseract.image_to_data(
            image, lang=ocr_languages(pytesseract), output_type=Output.DICT
        )
    except Exception as exc:
        raise OcrUnavailable from exc
    words: list[OcrWord] = []
    for index, text in enumerate(data["text"]):
        if not str(text).strip():
            continue
        words.append(
            OcrWord(
                text=str(text),
                left=int(data["left"][index]),
                top=int(data["top"][index]),
                width=int(data["width"][index]),
                height=int(data["height"][index]),
                line=(
                    int(data["block_num"][index]),
                    int(data["par_num"][index]),
                    int(data["line_num"][index]),
                    int(data["page_num"][index]),
                ),
            )
        )
    return words


OCR_BACKEND = ocr_words


def _offsets(
    groups: list[list[OcrWord]], separator: str
) -> tuple[str, list[tuple[int, int, OcrWord]]]:
    parts: list[str] = []
    positions: list[tuple[int, int, OcrWord]] = []
    cursor = 0
    for group_index, group in enumerate(groups):
        if group_index:
            parts.append(separator)
            cursor += len(separator)
        for word_index, word in enumerate(group):
            if word_index:
                parts.append(" ")
                cursor += 1
            positions.append((cursor, cursor + len(word.text), word))
            parts.append(word.text)
            cursor += len(word.text)
    return "".join(parts), positions


def find_boxes(
    words: list[OcrWord], width: int | None = None, height: int | None = None
) -> list[Box]:
    lines: dict[tuple[int, int, int, int], list[OcrWord]] = {}
    for word in words:
        lines.setdefault(word.line, []).append(word)
    ordered = [
        sorted(group, key=lambda w: w.left)
        for _key, group in sorted(
            lines.items(), key=lambda item: (item[0][3], item[0][0], item[0][1], item[0][2])
        )
    ]
    found: dict[tuple[int, int, int, int], Box] = {}
    # Per-line views plus one whole-page view so context spanning lines works.
    for groups in [[group] for group in ordered] + [ordered]:
        text, positions = _offsets(groups, " ")
        for start, end, category in sensitive_spans(text):
            for word_start, word_end, word in positions:
                if word_start < end and word_end > start:
                    left = max(0, word.left - BOX_PADDING)
                    top = max(0, word.top - BOX_PADDING)
                    right = word.left + word.width + BOX_PADDING
                    bottom = word.top + word.height + BOX_PADDING
                    if width is not None:
                        right = min(right, width)
                    if height is not None:
                        bottom = min(bottom, height)
                    if right <= left or bottom <= top:
                        continue
                    key = (left, top, right - left, bottom - top)
                    found.setdefault(key, Box(*key, category))
    return sorted(found.values(), key=lambda b: (b.top, b.left))


def _open(data: bytes) -> Image.Image:
    Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError) as exc:
        raise ValueError("Content does not match the allowed file type.") from exc
    return ImageOps.exif_transpose(image)


def detect_boxes(image: Image.Image) -> list[Box]:
    """OCR any Pillow image and return boxes in its pixel space. May raise OcrUnavailable."""
    gray = image.convert("L")
    scale = 2 if max(gray.size) < OCR_UPSCALE_BELOW else 1
    if scale > 1:
        gray = gray.resize((gray.width * scale, gray.height * scale), Image.Resampling.LANCZOS)
    words = OCR_BACKEND(gray)
    from domains.issues.services import masking_rules_cached

    with masking_rules_cached():
        boxes = find_boxes(words, gray.width, gray.height)
    if scale == 1:
        return boxes
    scaled = {
        (
            b.left // scale,
            b.top // scale,
            -(-b.width // scale),
            -(-b.height // scale),
        ): b.category
        for b in boxes
    }
    return [Box(*key, category) for key, category in scaled.items()]


def draw_boxes(image: Image.Image, boxes: list[Box]) -> Image.Image:
    draw = ImageDraw.Draw(image)
    for box in boxes:
        draw.rectangle(
            [box.left, box.top, box.left + box.width - 1, box.top + box.height - 1],
            fill=(0, 0, 0),
        )
    return image


def _encode(image: Image.Image, suffix: str) -> bytes:
    out = io.BytesIO()
    suffix = suffix.lower()
    if suffix in (".jpg", ".jpeg"):
        fresh = Image.new("RGB", image.size)
        fresh.paste(image.convert("RGB"))
        fresh.save(out, format="JPEG", quality=90)
    elif suffix == ".gif":
        fresh = Image.new("RGB", image.size)
        fresh.paste(image.convert("RGB"))
        fresh.save(out, format="GIF")
    else:
        mode = "RGBA" if "A" in image.getbands() or "transparency" in image.info else "RGB"
        fresh = Image.new(mode, image.size)
        fresh.paste(image.convert(mode))
        fresh.save(out, format="PNG")
    return out.getvalue()


MAX_GIF_FRAMES = 100


def _sanitize_animated_gif(data: bytes) -> SanitizeResult | None:
    """Mask every frame of an animated GIF and keep the animation; None if not animated."""
    from PIL import ImageSequence

    Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
    try:
        source = Image.open(io.BytesIO(data))
        frame_count = getattr(source, "n_frames", 1)
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError) as exc:
        raise ValueError("Content does not match the allowed file type.") from exc
    if frame_count <= 1:
        return None
    if frame_count > MAX_GIF_FRAMES:
        raise ValueError(f"Animated GIFs can have at most {MAX_GIF_FRAMES} frames.")
    if source.size[0] * source.size[1] * frame_count > MAX_IMAGE_PIXELS * 2:
        raise ValueError("This animated GIF is too large to check.")
    loop = source.info.get("loop", 0)
    frames: list[Image.Image] = []
    durations: list[int] = []
    found: dict[tuple[int, int, int, int], Box] = {}
    status = "DONE"
    try:
        for frame in ImageSequence.Iterator(source):
            # A fresh image carries no comment extension or other metadata.
            fresh = Image.new("RGB", source.size)
            fresh.paste(frame.convert("RGB"))
            durations.append(int(frame.info.get("duration", 100)))
            frames.append(fresh)
    except (OSError, ValueError) as exc:
        raise ValueError("Content does not match the allowed file type.") from exc
    try:
        for fresh in frames:
            for box in detect_boxes(fresh):
                found.setdefault((box.left, box.top, box.width, box.height), box)
    except OcrUnavailable as exc:
        logger.warning("Image OCR unavailable: %s", type(exc.__cause__ or exc).__name__)
        found, status = {}, "UNAVAILABLE"
    boxes = sorted(found.values(), key=lambda b: (b.top, b.left))
    for fresh in frames:
        draw_boxes(fresh, boxes)
    out = io.BytesIO()
    frames[0].save(
        out,
        format="GIF",
        save_all=True,
        append_images=frames[1:],
        duration=durations,
        loop=loop,
        disposal=2,
    )
    width, height = frames[0].size
    return SanitizeResult(out.getvalue(), boxes, len(boxes), status, width, height)


def sanitize_image(data: bytes, suffix: str) -> SanitizeResult:
    if suffix.lower() == ".gif":
        animated = _sanitize_animated_gif(data)
        if animated is not None:
            return animated
    image = _open(data)
    if suffix.lower() == ".gif":
        image.seek(0)
    work: Any = image.convert("RGBA" if suffix.lower() == ".png" else "RGB")
    try:
        boxes = detect_boxes(work)
        status = "DONE"
    except OcrUnavailable as exc:
        logger.warning("Image OCR unavailable: %s", type(exc.__cause__ or exc).__name__)
        boxes, status = [], "UNAVAILABLE"
    if boxes:
        draw_boxes(work, boxes)
    return SanitizeResult(
        data=_encode(work, suffix),
        boxes=boxes,
        hidden_count=len(boxes),
        ocr_status=status,
        width=work.width,
        height=work.height,
    )
