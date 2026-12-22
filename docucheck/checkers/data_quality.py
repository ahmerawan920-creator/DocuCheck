"""Pandas-based data checks for tabular files (values may arrive as text or native types)."""
import math
import re
from collections import Counter
from datetime import date, datetime
import pandas as pd
from docucheck.models import Error

_THOUSANDS = re.compile(r"^-?\d{1,3}(,\d{3})+(\.\d+)?$")


def _is_missing(v) -> bool:
    try:
        if pd.isna(v):
            return True
    except (TypeError, ValueError):
        pass
    return isinstance(v, str) and not v.strip()


def _to_number(v):
    """Return a finite float for numbers or numeric-looking text, else None."""
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)) or type(v).__module__ == "numpy":
        try:
            f = float(v)
        except (TypeError, ValueError):
            return None
        return f if math.isfinite(f) else None
    if isinstance(v, str):
        s = v.strip()
        if _THOUSANDS.match(s):
            s = s.replace(",", "")
        try:
            f = float(s)
        except ValueError:
            return None
        return f if math.isfinite(f) else None
    return None


def _kind(v) -> str:
    if _to_number(v) is not None:
        return "number"
    if isinstance(v, bool):
        return "boolean"
    if isinstance(v, (datetime, date, pd.Timestamp)):
        return "date"
    return "text"


def check_dataframe(df: pd.DataFrame, sheet_name="CSV") -> list[Error]:
    errors = []
    df = df.dropna(how="all")
    for col in df.columns:
        loc = f"{sheet_name}, column '{col}'"
        values = list(df[col])
        missing = sum(_is_missing(v) for v in values)
        if missing:
            errors.append(Error("Missing values", "medium", loc, f"{missing} empty value(s)",
                                "Fill, remove, or explicitly mark missing values.",
                                "Column contains null/empty values.", "Pandas"))
        present = [v for v in values if not _is_missing(v)]
        if not present:
            continue

        kinds = Counter(_kind(v) for v in present)
        dominant, dominant_count = kinds.most_common(1)[0]
        if len(kinds) > 1 and not (dominant == "text" and set(kinds) == {"text", "number"}):
            odd = [str(v) for v in present if _kind(v) != dominant]
            errors.append(Error("Mixed data types", "medium", loc,
                                f"{len(odd)} value(s) are not {dominant}: " + ", ".join(repr(o[:40]) for o in odd[:3]),
                                f"Normalize the column to one intended data type ({dominant}).",
                                "Mixed types can cause downstream processing problems.", "Pandas"))

        if dominant == "number":
            numbers = pd.Series([n for n in (_to_number(v) for v in present) if n is not None])
            if len(numbers) >= 5:
                q1, q3 = numbers.quantile(.25), numbers.quantile(.75)
                iqr = q3 - q1
                if iqr > 0:
                    out = numbers[(numbers < q1 - 1.5 * iqr) | (numbers > q3 + 1.5 * iqr)]
                    if len(out):
                        sample = ", ".join(f"{x:g}" for x in out.head(3))
                        errors.append(Error("Potential outlier", "low", loc,
                                            f"{len(out)} value(s) outside the 1.5×IQR range, e.g. {sample}",
                                            "Inspect flagged values; outliers may be valid.",
                                            "Statistical outlier screening is a review aid, not proof of bad data.",
                                            "Pandas"))
    dupes = int(df.duplicated().sum())
    if dupes:
        errors.append(Error("Duplicate rows", "medium", sheet_name, f"{dupes} duplicate row(s)",
                            "Review and remove duplicate records if unintended.",
                            "Entire rows are duplicated.", "Pandas"))
    return errors
