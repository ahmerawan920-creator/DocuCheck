"""LanguageTool grammar/spelling and optional spaCy sentence segmentation."""
import re
import time
from docucheck.config import LANGUAGETOOL_SERVER
from docucheck.models import Error, DocumentUnit, TABULAR_KINDS


def classify_match(match):
    """Return (type, severity) for a LanguageTool match (language-tool-python 2.x API)."""
    issue = str(getattr(match, "ruleIssueType", "") or "").lower()
    rule = str(getattr(match, "ruleId", "") or "").upper()
    category = str(getattr(match, "category", "") or "").upper()
    is_spelling = (issue == "misspelling" or category == "TYPOS"
                   or any(tag in rule for tag in ("MORFOLOGIK", "HUNSPELL", "SPELLER", "SPELL")))
    if is_spelling:
        message = str(getattr(match, "message", "") or "")
        if "British English" in message or "American English" in message:
            return "Spelling (regional variant)", "low"  # valid in the other English variant
        return "Spelling", "medium"
    if issue == "grammar":
        return "Grammar", "high"
    if issue in ("style", "typographical", "whitespace", "register", "locale-violation"):
        return "Grammar", "low"
    return "Grammar", "medium"


def _pieces(text: str, limit: int):
    """Split text into <=limit pieces at whitespace, yielding (offset, piece)."""
    pos = 0
    while pos < len(text):
        end = min(len(text), pos + limit)
        if end < len(text):
            cut = max(text.rfind("\n", pos, end), text.rfind(" ", pos, end))
            if cut > pos:
                end = cut + 1
        yield pos, text[pos:end]
        pos = end


def _batches(units, limit=3500, sep="\n\n"):
    """Join small units into requests of <=limit characters.
    Yields (text, parts) where parts is a list of (start, end, unit)."""
    text, parts = "", []
    for unit in units:
        for _, piece in _pieces(unit.text, limit):
            if parts and len(text) + len(sep) + len(piece) > limit:
                yield text, parts
                text, parts = "", []
            if parts:
                text += sep
            parts.append((len(text), len(text) + len(piece), unit))
            text += piece
    if parts:
        yield text, parts


def check_grammar(units: list[DocumentUnit], language="en-US", progress=None) -> list[Error]:
    """Run LanguageTool. progress(done, total) is called after every request."""
    errors = []
    remote = bool(LANGUAGETOOL_SERVER)
    report = progress or (lambda done, total: None)
    try:
        import language_tool_python
        tool = (language_tool_python.LanguageTool(language, remote_server=LANGUAGETOOL_SERVER)
                if remote else language_tool_python.LanguageTool(language))
    except Exception as exc:
        return [Error("Grammar checker unavailable", "low", "Document", str(exc),
                      "Install Java and language-tool-python, then retry.",
                      "LanguageTool could not start.", "system")]

    # Table rows are "column: value" strings, not prose; skip them and non-text lines.
    prose = [u for u in units if u.kind not in TABULAR_KINDS and re.search(r"[A-Za-z]{2}", u.text)]
    # Remote server: batch many lines into one request (far fewer rate-limit waits).
    work = list(_batches(prose)) if remote else [(u.text, [(0, len(u.text), u)]) for u in prose]
    total, done, failures = len(work), 0, 0
    report(0, total)
    try:
        for piece, parts in work:
            unit = parts[0][2]
            for attempt in (1, 2):
                try:
                    if remote and (done or attempt > 1):
                        time.sleep(3.2)  # public server: ~20 requests/minute
                    for match in tool.check(piece):
                        start = max(0, match.offset)
                        owner = next((p for p in parts if p[0] <= start < p[1]), None)
                        if owner is None:
                            continue  # match on the separator between two units
                        original = piece[start:min(owner[1], start + max(1, match.errorLength))]
                        if not re.search(r"[A-Za-z0-9]", original):
                            continue  # whitespace, dot leaders ("....") and symbols: layout, not language
                        replacement = match.replacements[0] if match.replacements else "Review manually"
                        typ, severity = classify_match(match)
                        errors.append(Error(typ, severity, owner[2].location, original, replacement,
                                            getattr(match, "message", "Language issue detected."), "LanguageTool"))
                    break
                except Exception as exc:
                    limited = "429" in str(exc) or "too many" in str(exc).lower()
                    if remote and limited and attempt == 1:
                        time.sleep(30)  # rate limited: wait, then retry this piece once
                        continue
                    failures += 1
                    if failures <= 5:
                        errors.append(Error("Grammar check warning", "low", unit.location, str(exc)[:200],
                                            "Review this section manually.", "LanguageTool failed on this part.",
                                            "system"))
                    break
            done += 1
            report(done, total)
    finally:
        try:
            tool.close()
        except Exception:
            pass
    return errors


def sentence_segments(text: str):
    """Return spaCy sentence strings when spaCy is installed; otherwise use a regex fallback."""
    try:
        import spacy
        try:
            nlp = spacy.load("en_core_web_sm")
        except OSError:
            nlp = spacy.blank("en")
            nlp.add_pipe("sentencizer")
        return [s.text for s in nlp(text).sents]
    except Exception:
        return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
