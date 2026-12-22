"""Report shaping and duplicate suppression."""
import re
from docucheck.models import Error

_WEIGHTS = {"high": 5, "medium": 2, "low": 1}


def _natural(s: str):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]


def deduplicate(errors: list[Error]) -> list[Error]:
    unique, seen = [], set()
    for e in errors:
        key = (e.type.lower(), e.location.lower(), re.sub(r"\s+", " ", e.text.lower()), e.suggestion.lower())
        if key not in seen:
            seen.add(key)
            unique.append(e)
    order = {"high": 0, "medium": 1, "low": 2}
    return sorted(unique, key=lambda e: (order.get(e.severity, 3), _natural(e.location)))


def summary(errors):
    counts = {}
    for e in errors:
        counts[e.type] = counts.get(e.type, 0) + 1
    return {"total": len(errors), "by_type": counts,
            "by_severity": {s: sum(e.severity == s for e in errors) for s in ("high", "medium", "low")}}


def quality_score(errors, word_count=None) -> int:
    """Heuristic 0-100 score: severity-weighted findings per word, so long documents
    are not punished just for being long. Not a certified quality rating."""
    penalty = sum(_WEIGHTS.get(e.severity, 1) for e in errors)
    words = max(50, word_count or 100)
    return max(0, round(100 - 200 * penalty / words))


def parse_ignore_words(*sources) -> set[str]:
    """Parse comma/space/newline separated words; '#' starts a comment."""
    words = set()
    for src in sources:
        for line in (src or "").splitlines():
            for w in re.split(r"[,\s]+", line.split("#", 1)[0]):
                if w.strip():
                    words.add(w.strip().lower())
    return words


def filter_ignored(errors: list[Error], words: set[str]) -> list[Error]:
    """Drop spelling findings for words the user marked as correct (names, loanwords)."""
    if not words:
        return errors

    def ignored(e: Error) -> bool:
        if not e.type.startswith("Spelling"):
            return False
        text = e.text.strip().lower()
        if text in words:
            return True
        parts = [p for p in re.split(r"[-\u2010-\u2015]", text) if p]
        return len(parts) > 1 and all(p in words or len(p) <= 2 for p in parts)

    return [e for e in errors if not ignored(e)]


def filter_repeated_spelling(errors: list[Error], text: str, min_count: int = 5) -> list[Error]:
    """A 'misspelled' word that appears many times is almost always a name or a technical term
    (Streamlit, Bahria, ...), not a typo. Hide spelling findings for words seen >= min_count times."""
    if min_count <= 0:
        return errors
    cache = {}

    def count(word: str) -> int:
        if word not in cache:
            cache[word] = len(re.findall(r"(?<!\w)" + re.escape(word) + r"(?!\w)", text, re.I))
        return cache[word]

    return [e for e in errors if not (e.type == "Spelling" and e.text.strip() and count(e.text.strip()) >= min_count)]


_NAME = r"[A-Z][A-Za-z]+(?:[ \t]+[A-Z][A-Za-z]+){0,3}"
# Places where a document itself tells us "this is a person's name".
_NAME_CONTEXTS = (
    rf"(?:Name\s*:|SUPERVISOR\s*:|Supervisor\s*:|S/\s?Lt\.?|Dr\.|DR\.|Prof\.|Mr\.|Ms\.|Sir)[ \t]*(?:(?:S/\s?Lt|Dr|DR)\.?[ \t]*)?({_NAME})",
    rf"written by\s+((?:(?:S/\s?Lt\.?\s*)?{_NAME}(?:\s*,\s*|\s+and\s+)?){{1,5}})",
    r"(?:\b[A-Z]\.[ \t]*){1,3}([A-Z][a-z]+)",  # references: "R. W. Pazzi"
)


def detect_names(text: str) -> set[str]:
    names = set()
    for pattern in _NAME_CONTEXTS:
        for match in re.finditer(pattern, text):
            names.update(w.lower() for w in re.findall(r"[A-Za-z]{2,}", match.group(1)) if w[0].isupper())
    return names - {"and", "lt"}


def filter_names_and_terms(errors: list[Error], text: str) -> list[Error]:
    """Hide spelling findings for people's names, CamelCase product names and short acronyms."""
    names = detect_names(text)

    def keep(e: Error) -> bool:
        if not e.type.startswith("Spelling"):
            return True
        word = e.text.strip()
        parts = re.findall(r"[A-Za-z]+", word)
        if parts and all(p.lower() in names for p in parts):
            return False
        if re.search(r"[a-z][A-Z]", word):  # FastAPI, PreMixer, TrafficNet
            return False
        return not re.fullmatch(r"[A-Z]{2,5}s?(?:-[A-Z]{2,5}s?)?", word)  # SAHI, UTMSs

    return [e for e in errors if keep(e)]
