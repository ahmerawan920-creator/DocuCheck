"""Plain-text parser."""
from docucheck.models import DocumentUnit, ParsedDocument


def parse_txt(data: bytes, filename: str) -> ParsedDocument:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    units = [DocumentUnit(line, f"Line {i}")
             for i, line in enumerate(text.splitlines(), 1) if line.strip()]
    return ParsedDocument(filename, "TXT", units, [], text)
