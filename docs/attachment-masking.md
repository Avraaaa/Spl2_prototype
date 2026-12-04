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
   JPEG is saved at quality 90, GIF keeps only its first frame.
3. `POST /api/attachments/redaction-preview/` (multipart `file`) returns box geometry,
   categories and a notice. It never returns recognised text and stores nothing.
   Coordinates use the orientation-corrected image, as shown in the browser.

Metadata is always removed, even when OCR is unavailable. If OCR is unavailable the
upload still succeeds with `ocr_status = UNAVAILABLE`, and the user is told to cover
sensitive content themselves.

## Installing Tesseract on Windows

1. Install the UB Mannheim build of Tesseract and tick the Bengali (`ben`) language data
   (English `eng` is included).
2. If `tesseract.exe` is not on `PATH`, set `TESSERACT_CMD` to its full path.
3. `OCR_LANGUAGES` overrides the language list (default `ben+eng`).

## Limits

Automatic detection can miss items: low contrast, small or stylised text, handwriting and
poor Bangla recognition all reduce accuracy. Always check the result, and use the manual
box tool as the backup. Scanned PDFs are handled in a later task and reuse the same
`detect_boxes`/`draw_boxes` functions.
