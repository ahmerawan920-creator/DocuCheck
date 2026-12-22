"""DOCX parser with paragraph and table cell locations."""
from io import BytesIO
from docx import Document
from docucheck.models import DocumentUnit, ParsedDocument


def parse_docx(data: bytes, filename: str) -> ParsedDocument:
    try:
        doc = Document(BytesIO(data))
    except Exception as exc:
        raise ValueError(f"Could not read DOCX (corrupt or unsupported): {exc}") from exc
    units, text_parts = [], []
    for i, para in enumerate(doc.paragraphs, 1):
        if para.text.strip():
            units.append(DocumentUnit(para.text, f"Paragraph {i}"))
            text_parts.append(para.text)
    for ti, table in enumerate(doc.tables, 1):
        seen = set()  # merged cells repeat the same underlying cell; read each once
        for ri, row in enumerate(table.rows, 1):
            for ci, cell in enumerate(row.cells, 1):
                if cell._tc in seen:
                    continue
                seen.add(cell._tc)
                if cell.text.strip():
                    units.append(DocumentUnit(cell.text, f"Table {ti}, row {ri}, cell {ci}", "cell"))
                    text_parts.append(cell.text)
    seen_hf = set()
    for si, section in enumerate(doc.sections, 1):
        for name, part in (("header", section.header), ("footer", section.footer)):
            if part.is_linked_to_previous:
                continue
            for para in part.paragraphs:
                value = para.text.strip()
                if value and (name, value) not in seen_hf:
                    seen_hf.add((name, value))
                    units.append(DocumentUnit(para.text, f"Section {si} {name}", "text"))
                    text_parts.append(para.text)
    return ParsedDocument(filename, "DOCX", units, [], "\n".join(text_parts))
