# Attachment image masking

Uploaded images (PNG, JPEG, GIF) are sanitised on the server before they are stored.
A preview endpoint lets the user see the automatic result before submitting.

## What is masked

Text found in a screenshot by OCR is checked with the same masker used for typed text
(`mask_sensitive`): account numbers, card numbers, OTPs, NID numbers (including Bangla
digits), phone numbers, email addresses and any active administrator masking pattern.
Each matching word gets a solid black box drawn into the image.

## How

1. Tesseract (languages `ben+eng`) returns word boxes. The OCR text is diffed against its
   masked form to find sensitive spans, and every overlapping word is boxed (2 px padding).
2. The image is orientation-corrected, boxed and re-encoded into a fresh image, so no
   metadata survives (EXIF device and GPS data, PNG text chunks, ICC profiles).
   JPEG is saved at quality 90. Animated GIFs keep every frame (up to 100) and their
   timing; each frame is OCR'd and all boxes are drawn on every frame. In the browser editor an
   unedited GIF is sent as is; drawing on it turns it into a still PNG.
3. `POST /api/attachments/redaction-preview/` (multipart `file`) returns box geometry,
   categories and a notice. It never returns recognised text and stores nothing.
   Coordinates use the orientation-corrected image, as shown in the browser.

Metadata is always removed, even when OCR is unavailable. If OCR is unavailable the
upload still succeeds with `ocr_status = UNAVAILABLE`, and the user is told to cover
sensitive content themselves.

## Installing Tesseract on Windows

Tesseract 5.4 (UB Mannheim build) is installed on the development laptop at
`C:Program FilesTesseract-OCR`; `node scripts/dev.mjs` sets `TESSERACT_CMD` automatically
when that file exists. To install elsewhere: `winget install --id UB-Mannheim.TesseractOCR -e`.

The installer ships only English. Bengali data lives in a project-local, git-ignored folder
(the launcher sets `TESSDATA_PREFIX` when it exists). Run once from the repository root:

```
mkdir models	essdata
copy "C:Program FilesTesseract-OCR	essdataeng.traineddata" models	essdatacopy "C:Program FilesTesseract-OCR	essdataosd.traineddata" models	essdatacurl -L -o models	essdataen.traineddata https://github.com/tesseract-ocr/tessdata/raw/main/ben.traineddata
```

- `OCR_LANGUAGES` sets the languages (default `ben+eng`). Languages without installed data are
  skipped with a warning, so English OCR keeps working while Bengali data is missing.
- `OCR_ENABLED=0` switches OCR off (the test launcher always does this; tests use a fake engine).

## Checking Bangla OCR

`services/api/tests/fixtures/ocr_bangla_sensitive.png` is a synthetic, browser-rendered Bangla
screenshot (NID, card, account, mobile, OTP and an English NID). The regular test suite replays
the words Tesseract read from it; to run the real engine as well:

```
$env:OCR_INTEGRATION="1"; node scripts/dev.mjs pytest -q services/api/tests/test_p10_t9_bangla_ocr.py
```

Render Bangla test images with a browser, not Pillow: this Pillow build has no text shaping
(`raqm`), so its Bangla is garbled and OCR misreads it, which says nothing about real screenshots.

## Limits

Automatic detection can miss items: low contrast, small or stylised text, handwriting and
poor Bangla recognition all reduce accuracy. Always check the result, and use the manual
box tool as the backup.

## Documents (PDF, DOCX, XLSX)

Uploaded and previewed documents are checked on the server with the same masker as text and images (built-in rules plus administrator masking patterns). Nothing is stored by the preview endpoint.

- **How Office files are edited**: DOCX and XLSX files are masked directly in their XML parts, so charts, images, styles and formatting are kept. Each replacement is written into the run where the sensitive value starts and the rest of the value is removed from the following runs, so the surrounding formatting stays. Cached copies of values (chart caches, pivot caches, drawings) are masked too; a sensitive number in a numeric cache becomes 0. XML entities are never expanded and packages over 100 MB uncompressed are rejected.
- **DOCX**: text in the body, tables, text boxes, headers, footers, footnotes, comments, tracked deletions and field codes is masked. Author, last-modified-by, title, subject, keywords, category and description are removed from the core properties; custom properties, thumbnails and the Company/Manager fields are removed.
- **XLSX**: shared and inline strings, rich-text runs, cell comments and sheet headers/footers are masked; numeric cells whose digits the masker would hide (for example a 16-digit card stored as a number) become text cells with the masked value. Formulas are left unchanged. The same document properties are removed.
- **Unreadable documents are rejected** (owner decision 2026-12-04): a PDF, DOCX or XLSX that cannot be opened cannot be checked, so the upload fails with a message asking the user to save it again or export it as PDF. Nothing is stored.
- **PDF**: text-layer pages are masked from the extracted text. If anything is hidden, every page is re-rendered as an image (about 144 dpi) with black boxes and saved as an image-only PDF, so hidden text cannot be recovered; the text layer is lost in that case. Pages with no text layer (scans) go through OCR; if OCR is unavailable the document is still accepted and marked `UNAVAILABLE` (it was readable; only the scanned pages could not be checked). PDFs without anything to hide are rewritten with author, producer and XMP metadata removed and keep their text. Rotated pages with a match are blacked out completely.
- **Limits**: encrypted PDFs are rejected, PDFs have at most 200 pages, and the masked result must stay under 10 MB. Embedded images in Office files are not OCR'd or stripped of EXIF. PPTX files are not masked. Automatic masking can miss items, so users are always told to check the document.
