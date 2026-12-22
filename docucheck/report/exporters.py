"""CSV and PDF report exports."""
import os
from io import BytesIO
from xml.sax.saxutils import escape
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

_FONT_CANDIDATES = [
    r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\segoeui.ttf",
    "/Library/Fonts/Arial Unicode.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/dejavu/DejaVuSans.ttf",
]
_font_name = None


def _font() -> str:
    """Use a Unicode TrueType font when one is installed; fall back to built-in Helvetica."""
    global _font_name
    if _font_name is None:
        _font_name = "Helvetica"
        for path in _FONT_CANDIDATES:
            if os.path.exists(path):
                try:
                    pdfmetrics.registerFont(TTFont("DocuCheckSans", path))
                    _font_name = "DocuCheckSans"
                    break
                except Exception:
                    continue
    return _font_name


def _csv_safe(value) -> str:
    """Neutralise spreadsheet formula injection (cells starting with = + - @)."""
    s = "" if value is None else str(value)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


def to_csv(errors):
    cols = ["type", "severity", "location", "text", "suggestion", "explanation", "source"]
    rows = [{c: _csv_safe(e.to_dict()[c]) for c in cols} for e in errors]
    return pd.DataFrame(rows, columns=cols).to_csv(index=False).encode("utf-8-sig")


def to_pdf(filename, errors):
    font = _font()
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=landscape(A4), rightMargin=12 * mm, leftMargin=12 * mm)
    styles = getSampleStyleSheet()
    title = ParagraphStyle("DCTitle", parent=styles["Title"], fontName=font)
    normal = ParagraphStyle("DCNormal", parent=styles["Normal"], fontName=font)
    cell = ParagraphStyle("DCCell", parent=styles["Normal"], fontName=font, fontSize=7, leading=9,
                          wordWrap="CJK")  # CJK wrapping also breaks long URLs/words
    head = ParagraphStyle("DCHead", parent=cell, textColor=colors.white)

    def p(value, style=cell, limit=350):
        return Paragraph(escape(str(value)[:limit]), style)

    story = [Paragraph("DocuCheck - Document Analysis Report", title),
             Paragraph(escape(f"File: {filename} | Total findings: {len(errors)}"), normal),
             Spacer(1, 8 * mm)]
    data = [[p(h, head) for h in ("Type", "Severity", "Location", "Original text", "Suggested fix")]]
    for e in errors:
        data.append([p(e.type), p(e.severity.upper()), p(e.location), p(e.text), p(e.suggestion)])
    table = Table(data, colWidths=[35 * mm, 20 * mm, 35 * mm, 75 * mm, 75 * mm], repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#312e81")),
        ("GRID", (0, 0), (-1, -1), .35, colors.HexColor("#d1d5db")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f5f3ff")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(table)
    doc.build(story)
    return buffer.getvalue()
