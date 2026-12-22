"""Regex and deterministic text checks."""
import re
from datetime import datetime
from docucheck.models import Error, DocumentUnit

URL = re.compile(r"(?:https?://|www\.)[^\s<>]+", re.I)
EMAIL = re.compile(r"(?<![\w.%+-])[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I)
DMY = re.compile(r"(?<![\d/-])(?<!\d\.)(\d{1,2})[/-](\d{1,2})[/-](\d{4}|\d{2})(?![\d/-]|\.\d)")
ISO = re.compile(r"(?<![\d/-])(?<!\d\.)(\d{4})-(\d{1,2})-(\d{1,2})(?![\d/-]|\.\d)")
DOMAIN = re.compile(r"(?<![\w@.])(?:[a-z0-9-]+\.)+(?:com|org|net|edu|gov|pk|io|co)/[^\s<>]*", re.I)
MARKER = re.compile(r"\b(?:TODO|FIXME)\b", re.I)
# Grammatically valid repetitions ("I know that that is true", "he had had enough").
REPEAT_OK = {"that", "had"}


def _valid_date(y: int, m: int, d: int) -> bool:
    try:
        datetime(y, m, d)
        return True
    except ValueError:
        return False


def check_patterns(units: list[DocumentUnit]) -> list[Error]:
    errors = []
    for unit in units:
        s, loc = unit.text, unit.location
        protected = [m.span() for m in URL.finditer(s)] + [m.span() for m in EMAIL.finditer(s)]
        protected += [m.span() for m in DOMAIN.finditer(s)]

        def in_protected(pos: int) -> bool:
            return any(a <= pos < b for a, b in protected)

        # Same word twice in a row; at most one line break between them (a blank line is a new paragraph).
        for m in re.finditer(r"\b([A-Za-z]+)(?:[ \t]+|[ \t]*\n[ \t]*)\1\b", s, re.I):
            first, second = re.findall(r"[A-Za-z]+", m.group())
            if (first.lower() in REPEAT_OK or in_protected(m.start())
                    or (first.isupper() and len(first) > 1 and not second.isupper())):  # "HEADING" then "Heading text"
                continue
            errors.append(Error("Duplicate word", "medium", loc, m.group(), m.group(1),
                                "The same word appears twice consecutively."))
        for m in re.finditer(r"[ \t]{2,}", s):
            if m.start() == 0:  # leading indentation is not an error
                continue
            errors.append(Error("Extra spaces", "low", loc, m.group(), " ",
                                "Multiple consecutive spaces were found."))
        for m in re.finditer(r"[ \t]+([,.;:!?])", s):
            nxt = s[m.end():m.end() + 1]
            if m.start() == 0 or nxt == m.group(1):  # indentation or ellipsis
                continue
            errors.append(Error("Punctuation spacing", "low", loc, m.group(), m.group(1),
                                "Remove the space before punctuation."))
        for m in re.finditer(r"([,;:!?])([A-Za-z])", s):
            if in_protected(m.start()):  # URL query strings, e-mail addresses
                continue
            errors.append(Error("Missing space", "low", loc, m.group(), m.group(1) + " " + m.group(2),
                                "Add a space after punctuation."))
        for m in DMY.finditer(s):
            a, b, y = map(int, m.groups())
            year = y + 2000 if len(m.group(3)) == 2 else y
            # Day/month order is ambiguous, so only flag dates invalid in both orders.
            if not (_valid_date(year, a, b) or _valid_date(year, b, a)):
                errors.append(Error("Invalid date", "high", loc, m.group(),
                                    "Use a valid calendar date (for example, 2026-12-20).",
                                    "This numeric date does not represent a valid date."))
        for m in ISO.finditer(s):
            y, mo, d = map(int, m.groups())
            if not _valid_date(y, mo, d):
                errors.append(Error("Invalid date", "high", loc, m.group(),
                                    "Use a valid calendar date (for example, 2026-12-20).",
                                    "This ISO-style date does not represent a valid date."))
        for m in EMAIL.finditer(s):
            addr = m.group()
            if ".." in addr or addr.startswith(".") or ".@" in addr or "@." in addr:
                errors.append(Error("Invalid email", "high", loc, addr, "Review the email address.",
                                    "The email contains an invalid dot sequence."))
        m = MARKER.search(s)
        if m:
            errors.append(Error("Unresolved marker", "low", loc, m.group(),
                                "Resolve or remove this marker.", "A drafting marker remains in the document."))
    return errors
