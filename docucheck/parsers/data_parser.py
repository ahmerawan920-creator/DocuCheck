"""CSV/XLSX parser. Keeps cell locations and the original tables for quality checks."""
import csv
from io import BytesIO, StringIO
import pandas as pd
from docucheck.models import DocumentUnit, ParsedDocument


def _cell(value) -> str:
    try:
        return "" if pd.isna(value) else str(value)
    except (TypeError, ValueError):
        return str(value)


def _units_for(df, sheet=None, offset=0):
    prefix = f"Sheet '{sheet}', " if sheet else ""
    units = [DocumentUnit(str(col), f"{prefix}header '{col}'" if sheet else f"Header: {col}", "header")
             for col in df.columns]
    for idx, row in df.iterrows():
        parts = [f"{col}: {_cell(row[col])}" for col in df.columns if _cell(row[col]).strip()]
        if parts:
            label = f"{prefix}row {idx + 2 + offset}" if sheet else f"Row {idx + 2 + offset}"
            units.append(DocumentUnit(" | ".join(parts), label, "row"))
    return units


def parse_csv(data: bytes, filename: str):
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    body = text.lstrip("\r\n")
    lead = len(text[:len(text) - len(body)].splitlines())  # blank lines above the header
    text = body
    try:
        sep = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|").delimiter
    except csv.Error:
        sep = ","
    try:
        df = pd.read_csv(StringIO(text), dtype=object, sep=sep, skip_blank_lines=False)
    except pd.errors.EmptyDataError as exc:
        raise ValueError("Could not read CSV: the file has no data.") from exc
    except Exception as exc:
        raise ValueError(f"Could not read CSV: {exc}") from exc
    units = _units_for(df, offset=lead)
    return ParsedDocument(filename, "CSV", units, [], "\n".join(u.text for u in units), {"CSV": df})


def parse_xlsx(data: bytes, filename: str):
    try:
        sheets = pd.read_excel(BytesIO(data), sheet_name=None, dtype=object)
    except Exception as exc:
        raise ValueError(f"Could not read XLSX: {exc}") from exc
    if not sheets:
        raise ValueError("Could not read XLSX: the workbook has no sheets.")
    units = []
    for sheet, df in sheets.items():
        units.extend(_units_for(df, sheet))
    return ParsedDocument(filename, "XLSX", units, [], "\n".join(u.text for u in units), dict(sheets))
