"""Dispatch uploaded files to the matching parser."""
from pathlib import Path
from docucheck.models import ParsedDocument
from .pdf_parser import parse_pdf
from .docx_parser import parse_docx
from .text_parser import parse_txt
from .data_parser import parse_csv, parse_xlsx


def parse_upload(uploaded_file, use_ocr=True) -> ParsedDocument:
    name = Path(uploaded_file.name).name
    ext = Path(name).suffix.lower()
    data = uploaded_file.getvalue()
    if not data:
        raise ValueError("The uploaded file is empty.")
    if ext == ".pdf":
        return parse_pdf(data, name, use_ocr=use_ocr)
    if ext == ".docx":
        return parse_docx(data, name)
    if ext == ".txt":
        return parse_txt(data, name)
    if ext == ".csv":
        return parse_csv(data, name)
    if ext == ".xlsx":
        return parse_xlsx(data, name)
    raise ValueError(f"Unsupported file type: {ext or 'unknown'}")
