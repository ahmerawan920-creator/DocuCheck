"""PDF parser; OCR is used for pages with little/no embedded text."""
import io
import re
import pymupdf as fitz
from docucheck.models import DocumentUnit, ParsedDocument


_PAGE_NUMBER = re.compile(r"(?:[ivxlcdm]{1,6}|\d{1,3})", re.I)


def clean_pdf_text(text: str) -> str:
    """Remove PDF layout artifacts so they are not reported as document mistakes:
    runs of spaces, trailing spaces, a lone page number on the first/last line,
    and hyphens that only exist because a word was wrapped ("anomaly-\\ndetection")."""
    lines = [re.sub(r"[ \t]{2,}", " ", line).rstrip() for line in text.splitlines()]
    filled = [i for i, line in enumerate(lines) if line.strip()]
    for i in {filled[0], filled[-1]} if filled else ():
        if len(filled) > 1 and _PAGE_NUMBER.fullmatch(lines[i].strip()):
            lines[i] = ""
    joined = "\n".join(lines)
    # A blank line in the middle of a sentence is line spacing, not a new paragraph.
    joined = re.sub(r"(?<=[A-Za-z0-9,\-])\n{2,}(?=[a-z(])", "\n", joined)
    return re.sub(r"(?<=[A-Za-z])-\n(?=[a-z])", "-", joined).strip()


def _looks_scanned(page, text: str) -> bool:
    """No text at all, or only a little text on a page that is mostly one image."""
    if not text:
        return True
    if len(text) >= 200:
        return False
    area = abs(page.rect.width * page.rect.height)
    return any(abs((b[2] - b[0]) * (b[3] - b[1])) > 0.5 * area
               for b in (info["bbox"] for info in page.get_image_info()))


def parse_pdf(data: bytes, filename: str, use_ocr=True) -> ParsedDocument:
    try:
        pdf = fitz.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise ValueError(f"Could not open PDF: {exc}") from exc
    if pdf.needs_pass:
        pdf.close()
        raise ValueError("This PDF is password-protected. Unlock it and upload again.")

    units, warnings, all_text = [], [], []
    try:
        for index, page in enumerate(pdf, 1):
            page_text = clean_pdf_text(page.get_text("text"))
            if use_ocr and _looks_scanned(page, page_text):
                try:
                    import pytesseract
                    from PIL import Image
                    pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
                    image = Image.open(io.BytesIO(pix.tobytes("png")))
                    ocr_text = clean_pdf_text(pytesseract.image_to_string(image))
                    if len(ocr_text) > len(page_text):
                        page_text = ocr_text
                except Exception as exc:
                    warnings.append(f"Page {index}: OCR unavailable ({exc}). "
                                    "Install Tesseract and ensure it is on PATH.")
            if page_text:
                units.append(DocumentUnit(page_text, f"Page {index}"))
                all_text.append(page_text)
            else:
                warnings.append(f"Page {index}: no text extracted.")
    finally:
        pdf.close()
    return ParsedDocument(filename, "PDF", units, warnings, "\n".join(all_text))
