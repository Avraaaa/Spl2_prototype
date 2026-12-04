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
from decimal import Decimal, InvalidOperation
from typing import Any
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile

from lxml import etree
from PIL import Image

from . import redaction
from .redaction import Box, OcrUnavailable, sensitive_replacements, sensitive_spans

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


# Office files are edited part by part in their XML, so charts, images, styles and
# formatting survive; only text that the masker changes is touched.
MAX_UNCOMPRESSED_BYTES = 100 * 1024 * 1024
CORE_FIELDS = {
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
}
# Parts whose text is structural (names, styles); masking would corrupt the file.
SWEEP_EXCLUDED = (
    "[Content_Types].xml",
    "xl/workbook.xml",
    "xl/styles.xml",
    "xl/calcChain.xml",
    "word/styles.xml",
    "word/settings.xml",
    "word/fontTable.xml",
    "word/webSettings.xml",
    "word/numbering.xml",
)
_PARSER = etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=False)


def _parse(content: bytes) -> Any:
    return etree.fromstring(content, parser=_PARSER)


def _serialize(root: Any) -> bytes:
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


def _localname(element: Any) -> str:
    return etree.QName(element).localname if isinstance(element.tag, str) else ""


def strip_office_extras(zip_bytes: bytes) -> bytes:
    """Drop custom properties and thumbnails; clear author fields in core.xml and
    Company/Manager in app.xml."""
    out = io.BytesIO()
    with ZipFile(io.BytesIO(zip_bytes)) as source, ZipFile(out, "w", ZIP_DEFLATED) as target:
        for info in source.infolist():
            name = info.filename
            if name in DROPPED_PARTS:
                continue
            content = source.read(name)
            if name in ("docProps/app.xml", "docProps/core.xml"):
                fields = APP_FIELDS if name.endswith("app.xml") else CORE_FIELDS
                root = _parse(content)
                for element in list(root):
                    if _localname(element) in fields:
                        root.remove(element)
                content = _serialize(root)
            elif name in ("[Content_Types].xml", "_rels/.rels"):
                attribute = "PartName" if name.startswith("[") else "Target"
                root = _parse(content)
                for element in list(root):
                    if element.get(attribute, "").lstrip("/") in DROPPED_PARTS:
                        root.remove(element)
                content = _serialize(root)
            target.writestr(info, content)
    return out.getvalue()


def mask_text_nodes(nodes: list[Any]) -> int:
    """Mask the text spread over `nodes` (one logical string, e.g. a paragraph's runs).

    Each replacement goes into the node where the sensitive value starts and the rest
    of the value is removed from the following nodes, so every run keeps its formatting.
    Returns the number of sensitive values replaced.
    """
    texts = [node.text or "" for node in nodes]
    edits = sensitive_replacements("".join(texts))
    if not edits:
        return 0
    starts: list[int] = []
    position = 0
    for text in texts:
        starts.append(position)
        position += len(text)
    lengths = [len(text) for text in texts]
    for start, end, _category, replacement in reversed(edits):
        placed = False
        for index, node_start in enumerate(starts):
            node_end = node_start + lengths[index]
            if lengths[index] == 0 or node_end <= start or node_start >= end:
                continue
            local_start = max(start, node_start) - node_start
            local_end = min(end, node_end) - node_start
            current = texts[index]
            texts[index] = (
                current[:local_start] + ("" if placed else replacement) + current[local_end:]
            )
            placed = True
    for node, text in zip(nodes, texts, strict=True):
        if node.text != text:
            node.text = text
            if _localname(node) == "t":
                node.set(f"{{{XML_NS}}}space", "preserve")
    return len(edits)


def _sweep(root: Any) -> bool:
    """Mask cached copies of values (charts, pivot caches, drawings) in any XML part."""
    changed = False
    for element in root.iter():
        if not isinstance(element.tag, str):
            continue
        if element.text and len(element) == 0:
            masked = _masked_scalar(element.text)
            if masked is not None:
                element.text = masked
                changed = True
        value = element.get("v")
        if value:
            masked = _masked_scalar(value)
            if masked is not None:
                element.set("v", masked)
                changed = True
    return changed


def _number_digits(value: str) -> str | None:
    try:
        number = Decimal(value.strip())
    except (InvalidOperation, ValueError):
        return None
    if not number.is_finite() or number != number.to_integral_value():
        return None
    return str(int(number))


def _masked_scalar(value: str) -> str | None:
    digits = _number_digits(value)
    if digits is not None:
        # Numeric slots must stay numeric; the cell itself carries the masked text.
        return "0" if sensitive_spans(digits) else None
    masked = mask(value)
    return masked if masked != value else None


def _read_package(data: bytes) -> ZipFile:
    try:
        archive = ZipFile(io.BytesIO(data))
        total = sum(info.file_size for info in archive.infolist())
    except (BadZipFile, OSError, ValueError) as exc:
        raise UnreadableDocument(UNREADABLE) from exc
    if total > MAX_UNCOMPRESSED_BYTES:
        raise ValueError("This document is too large to check.")
    return archive


def _rewrite_package(data: bytes, edit: Any) -> tuple[bytes, int]:
    """Apply `edit(name, root) -> (count, changed)` to every XML part."""
    count = 0
    out = io.BytesIO()
    with _read_package(data) as source, ZipFile(out, "w", ZIP_DEFLATED) as target:
        for info in source.infolist():
            content = source.read(info.filename)
            if info.filename.endswith((".xml", ".rels")) and not info.filename.startswith(
                "docProps/"
            ):
                try:
                    root = _parse(content)
                except etree.XMLSyntaxError as exc:
                    raise UnreadableDocument(UNREADABLE) from exc
                found, changed = edit(info.filename, root)
                count += found
                if changed:
                    content = _serialize(root)
            target.writestr(info, content)
    return strip_office_extras(out.getvalue()), count


# ---------------------------------------------------------------- DOCX


def _w(tag: str) -> str:
    return f"{{{W_NS}}}{tag}"


def _docx_edit(name: str, root: Any) -> tuple[int, bool]:
    if name.endswith(".rels") or name.startswith(SWEEP_EXCLUDED):
        return 0, False
    paragraphs = list(root.iter(_w("p")))
    if not paragraphs:
        return 0, _sweep(root)
    count = 0
    for paragraph in paragraphs:
        for tag in ("t", "delText", "instrText"):
            nodes = [
                node
                for node in paragraph.iter(_w(tag))
                if next(node.iterancestors(_w("p")), None) is paragraph
            ]
            if nodes:
                count += mask_text_nodes(nodes)
    return count, count > 0


def _sanitize_docx(data: bytes) -> DocumentResult:
    output, count = _rewrite_package(data, _docx_edit)
    return DocumentResult(output, count, "NOT_APPLICABLE")


# ---------------------------------------------------------------- XLSX

S_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
HEADER_FOOTER = {"oddHeader", "evenHeader", "firstHeader", "oddFooter", "evenFooter", "firstFooter"}


def _s(tag: str) -> str:
    return f"{{{S_NS}}}{tag}"


def _text_nodes(container: Any) -> list[Any]:
    """<t> nodes of a string item, skipping phonetic guides (<rPh>)."""
    return [
        node
        for node in container.iter(_s("t"))
        if not any(_localname(parent) == "rPh" for parent in node.iterancestors())
    ]


def _mask_cells(root: Any) -> int:
    count = 0
    for cell in root.iter(_s("c")):
        kind = cell.get("t")
        if kind == "inlineStr":
            inline = cell.find(_s("is"))
            if inline is not None:
                count += mask_text_nodes(_text_nodes(inline))
            continue
        if cell.find(_s("f")) is not None or kind not in (None, "n"):
            continue
        value = cell.find(_s("v"))
        digits = _number_digits(value.text or "") if value is not None else None
        if value is None or digits is None or not sensitive_spans(digits):
            continue
        inline = etree.Element(_s("is"))
        text = etree.SubElement(inline, _s("t"))
        text.text = mask(digits)
        value.addprevious(inline)
        cell.remove(value)
        cell.set("t", "inlineStr")
        count += 1
    return count


def _xlsx_edit(name: str, root: Any) -> tuple[int, bool]:
    if name.endswith(".rels") or name.startswith(SWEEP_EXCLUDED):
        return 0, False
    local = _localname(root)
    if local == "sst":
        count = sum(mask_text_nodes(_text_nodes(item)) for item in root.iter(_s("si")))
        return count, count > 0
    if local == "worksheet":
        count = _mask_cells(root)
        for element in root.iter():
            if _localname(element) in HEADER_FOOTER and element.text:
                masked = mask(element.text)
                if masked != element.text:
                    element.text = masked
                    count += 1
        return count, count > 0
    if local == "comments":
        count = sum(mask_text_nodes(_text_nodes(comment)) for comment in root.iter(_s("comment")))
        return count, count > 0
    return 0, _sweep(root)


def _sanitize_xlsx(data: bytes) -> DocumentResult:
    output, count = _rewrite_package(data, _xlsx_edit)
    return DocumentResult(output, count, "NOT_APPLICABLE")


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
    from domains.issues.services import masking_rules_cached

    with masking_rules_cached():
        return _sanitize_document(data, suffix)


def _sanitize_document(data: bytes, suffix: str) -> DocumentResult:
    suffix = suffix.lower()
    if suffix == ".docx":
        return _sanitize_docx(data)
    if suffix == ".xlsx":
        return _sanitize_xlsx(data)
    if suffix == ".pdf":
        return _sanitize_pdf(data)
    raise UnreadableDocument(UNREADABLE)
