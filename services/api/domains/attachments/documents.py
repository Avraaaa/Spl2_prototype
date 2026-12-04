"""Document sanitising: mask sensitive text inside PDF, DOCX and XLSX files.

Text is extracted per format and masked with the same masker used everywhere
else (see `redaction.sensitive_spans`). Scanned PDF pages go through OCR. Hidden
metadata and author fields are removed. Automatic detection can miss items;
callers must tell users to check the result.
"""

from __future__ import annotations

import io
import logging
from dataclasses import dataclass
from typing import Any
from zipfile import ZipFile

from lxml import etree
from PIL import Image

from . import redaction
from .redaction import Box, OcrUnavailable, sensitive_spans

logger = logging.getLogger(__name__)

MAX_PDF_PAGES = 200
MAX_OUTPUT_BYTES = 10 * 1024 * 1024
UNREADABLE = "Content does not match the allowed file type."
DOCUMENT_SUFFIXES = {".pdf", ".docx", ".xlsx"}
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
XML_NS = "http://www.w3.org/XML/1998/namespace"
PKG_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
CT_NS = "http://schemas.openxmlformats.org/package/2006/content-types"
DROPPED_PARTS = {"docProps/custom.xml", "docProps/thumbnail.jpeg", "docProps/thumbnail.png"}
APP_FIELDS = {"Company", "Manager"}


class UnreadableDocument(ValueError):
    """The file could not be parsed, so it could not be checked."""


@dataclass(frozen=True)
class DocumentResult:
    data: bytes
    hidden_count: int
    ocr_status: str


def mask(text: str) -> str:
    from domains.issues.services import mask_sensitive

    return mask_sensitive(text)


def strip_office_extras(zip_bytes: bytes) -> bytes:
    """Drop custom properties and thumbnails, and clear Company/Manager in app.xml."""
    out = io.BytesIO()
    with ZipFile(io.BytesIO(zip_bytes)) as source, ZipFile(out, "w") as target:
        for info in source.infolist():
            name = info.filename
            if name in DROPPED_PARTS:
                continue
            content = source.read(name)
            if name == "docProps/app.xml":
                root = etree.fromstring(content)
                for element in list(root):
                    if etree.QName(element).localname in APP_FIELDS:
                        root.remove(element)
                content = etree.tostring(root, xml_declaration=True, encoding="UTF-8")
            elif name == "[Content_Types].xml":
                root = etree.fromstring(content)
                for element in list(root):
                    if element.get("PartName", "").lstrip("/") in DROPPED_PARTS:
                        root.remove(element)
                content = etree.tostring(root, xml_declaration=True, encoding="UTF-8")
            elif name == "_rels/.rels":
                root = etree.fromstring(content)
                for element in list(root):
                    if element.get("Target", "").lstrip("/") in DROPPED_PARTS:
                        root.remove(element)
                content = etree.tostring(root, xml_declaration=True, encoding="UTF-8")
            target.writestr(info, content)
    return out.getvalue()


# ---------------------------------------------------------------- DOCX


def _w(tag: str) -> str:
    return f"{{{W_NS}}}{tag}"


def _mask_paragraph(paragraph: Any, tag: str) -> int:
    nodes = [
        node
        for node in paragraph.iter(_w(tag))
        if next(node.iterancestors(_w("p")), None) is paragraph
    ]
    text = "".join(node.text or "" for node in nodes)
    spans = sensitive_spans(text)
    if not spans:
        return 0
    nodes[0].text = mask(text)
    nodes[0].set(f"{{{XML_NS}}}space", "preserve")
    for node in nodes[1:]:
        node.text = ""
    return len(spans)


def _mask_tree(root: Any) -> int:
    count = 0
    for paragraph in list(root.iter(_w("p"))):
        for tag in ("t", "delText"):
            count += _mask_paragraph(paragraph, tag)
    return count


def _word_parts(document: Any) -> list[Any]:
    return [
        part
        for part in document.part.package.iter_parts()
        if str(part.partname).startswith("/word/") and str(part.partname).endswith(".xml")
    ]


def _sanitize_docx(data: bytes) -> DocumentResult:
    import docx

    try:
        document = docx.Document(io.BytesIO(data))
        count = 0
        for part in _word_parts(document):
            element = getattr(part, "_element", None)
            if element is not None:
                count += _mask_tree(element)
                continue
            blob = getattr(part, "blob", b"")
            if blob and b"<w:p" in blob:
                root = etree.fromstring(blob)
                changed = _mask_tree(root)
                if changed:
                    part._blob = etree.tostring(root, xml_declaration=True, encoding="UTF-8")
                    count += changed
        props = document.core_properties
        for field in (
            "author",
            "last_modified_by",
            "comments",
            "keywords",
            "subject",
            "title",
            "category",
            "identifier",
            "content_status",
            "language",
            "version",
        ):
            setattr(props, field, "")
        out = io.BytesIO()
        document.save(out)
        return DocumentResult(strip_office_extras(out.getvalue()), count, "NOT_APPLICABLE")
    except Exception as exc:  # python-docx raises assorted errors on malformed packages
        raise UnreadableDocument(UNREADABLE) from exc


# ---------------------------------------------------------------- XLSX


def _mask_cell_value(value: Any) -> str | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, str):
        masked = mask(value)
        return masked if masked != value else None
    if isinstance(value, int | float):
        if isinstance(value, float):
            if not value.is_integer():
                return None
            value = int(value)
        digits = str(value)
        if sensitive_spans(digits):
            return mask(digits)
    return None


def _sanitize_xlsx(data: bytes) -> DocumentResult:
    import openpyxl

    try:
        workbook = openpyxl.load_workbook(io.BytesIO(data))
        count = 0
        for sheet in workbook.worksheets:
            for row in sheet.iter_rows():
                for cell in row:
                    if cell.data_type == "f":
                        continue
                    masked = _mask_cell_value(cell.value)
                    if masked is not None:
                        cell.value = masked
                        count += 1
                    if cell.comment is not None:
                        comment_text = mask(cell.comment.text)
                        if comment_text != cell.comment.text:
                            cell.comment.text = comment_text
                            count += 1
        props = workbook.properties
        for field in (
            "creator",
            "lastModifiedBy",
            "title",
            "subject",
            "description",
            "keywords",
            "category",
            "identifier",
            "contentStatus",
            "language",
            "version",
        ):
            setattr(props, field, "")
        out = io.BytesIO()
        workbook.save(out)
        return DocumentResult(strip_office_extras(out.getvalue()), count, "NOT_APPLICABLE")
    except Exception as exc:  # openpyxl raises assorted errors on malformed files
        raise UnreadableDocument(UNREADABLE) from exc


# ---------------------------------------------------------------- PDF

ENCRYPTED = "Encrypted PDFs cannot be checked; remove the password and try again."
TOO_BIG = "Masked document is larger than 10 MB."


def _text_boxes(page: Any, scale: float) -> tuple[list[Box], bool]:
    """Boxes (render pixels) for sensitive text on a page with a text layer.

    Returns (boxes, whole_page). whole_page is set when geometry cannot be trusted.
    """
    textpage = page.get_textpage()
    text = textpage.get_text_range()
    spans = sensitive_spans(text)
    if not spans:
        return [], False
    if len(text) != textpage.count_chars() or page.get_rotation() != 0:
        return [], True
    left0, _bottom0, _right0, top0 = page.get_cropbox()
    boxes: list[Box] = []
    for start, end, category in spans:
        current: list[float] | None = None
        for index in range(start, end):
            if not text[index].strip():
                continue
            left, bottom, right, top = textpage.get_charbox(index)
            if right <= left or top <= bottom:
                continue
            same_line = (
                current is not None
                and bottom < current[3]
                and top > current[1]
                and left <= current[2] + (top - bottom) * 2
            )
            if same_line and current is not None:
                current[0] = min(current[0], left)
                current[1] = min(current[1], bottom)
                current[2] = max(current[2], right)
                current[3] = max(current[3], top)
            else:
                if current is not None:
                    boxes.append(_pixel_box(current, left0, top0, scale, category))
                current = [left, bottom, right, top]
        if current is not None:
            boxes.append(_pixel_box(current, left0, top0, scale, category))
    return boxes, False


def _pixel_box(rect: list[float], left0: float, top0: float, scale: float, category: str) -> Box:
    pad = 1.0
    x1 = int((rect[0] - left0) * scale - pad)
    x2 = int((rect[2] - left0) * scale + pad) + 1
    y1 = int((top0 - rect[3]) * scale - pad)
    y2 = int((top0 - rect[1]) * scale + pad) + 1
    x1, y1 = max(0, x1), max(0, y1)
    return Box(x1, y1, max(1, x2 - x1), max(1, y2 - y1), category)


def _clean_pdf(reader: Any) -> bytes:
    from pypdf import PdfWriter

    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page)
    writer._info = None  # type: ignore[attr-defined]  # drop default Info dictionary
    trailer = writer._root_object
    trailer.pop("/Metadata", None)
    writer.add_metadata({})
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def _rasterise(
    pdf: Any, page_boxes: dict[int, list[Box]], whole: set[int], scale: float, quality: int | None
) -> bytes:
    images: list[Image.Image] = []
    for index in range(len(pdf)):
        image = pdf[index].render(scale=scale).to_pil().convert("RGB")
        if index in whole:
            image.paste((0, 0, 0), (0, 0, image.width, image.height))
        else:
            redaction.draw_boxes(image, page_boxes.get(index, []))
        images.append(image)
    out = io.BytesIO()
    extra: dict[str, Any] = {"quality": quality} if quality else {}
    images[0].save(
        out,
        "PDF",
        save_all=True,
        append_images=images[1:],
        resolution=72.0 * scale,
        **extra,
    )
    return out.getvalue()


def _sanitize_pdf(data: bytes) -> DocumentResult:
    import pypdf
    import pypdfium2 as pdfium

    try:
        reader = pypdf.PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ValueError(ENCRYPTED)
        page_total = len(reader.pages)
    except UnreadableDocument:
        raise
    except ValueError:
        raise
    except Exception as exc:
        raise UnreadableDocument(UNREADABLE) from exc
    if page_total == 0 or page_total > MAX_PDF_PAGES:
        raise ValueError(
            f"PDFs can have at most {MAX_PDF_PAGES} pages." if page_total else UNREADABLE
        )
    try:
        pdf = pdfium.PdfDocument(data)
    except Exception as exc:
        raise UnreadableDocument(UNREADABLE) from exc
    try:
        page_boxes: dict[int, list[Box]] = {}
        whole: set[int] = set()
        scanned = 0
        unavailable = False
        for index in range(len(pdf)):
            page = pdf[index]
            text = page.get_textpage().get_text_range()
            if text.strip():
                boxes, everything = _text_boxes(page, 2)
                if everything:
                    whole.add(index)
                if boxes:
                    page_boxes[index] = boxes
                continue
            scanned += 1
            image = page.render(scale=2).to_pil().convert("RGB")
            try:
                found = redaction.detect_boxes(image)
            except OcrUnavailable as exc:
                logger.warning("PDF OCR unavailable: %s", type(exc.__cause__ or exc).__name__)
                unavailable = True
                continue
            if found:
                page_boxes[index] = found
        if unavailable:
            status = "UNAVAILABLE"
        else:
            status = "DONE" if scanned else "NOT_APPLICABLE"
        hidden = sum(len(boxes) for boxes in page_boxes.values()) + len(whole)
        if not hidden:
            return DocumentResult(_clean_pdf(reader), 0, status)
        result = b""
        for scale, quality in ((2.0, None), (1.5, 70), (1.0, 60)):
            result = _rasterise(pdf, page_boxes, whole, scale, quality)
            if len(result) <= MAX_OUTPUT_BYTES:
                return DocumentResult(result, hidden, status)
        raise ValueError(TOO_BIG)
    finally:
        pdf.close()


def sanitize_document(data: bytes, suffix: str) -> DocumentResult:
    suffix = suffix.lower()
    if suffix == ".docx":
        return _sanitize_docx(data)
    if suffix == ".xlsx":
        return _sanitize_xlsx(data)
    if suffix == ".pdf":
        return _sanitize_pdf(data)
    raise UnreadableDocument(UNREADABLE)
