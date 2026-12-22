"""Cross-document terminology, date style, numbering and repeated statement checks."""
import re
from collections import Counter, defaultdict
from docucheck.models import Error, DocumentUnit, TABULAR_KINDS

WORD = re.compile(r"[A-Za-z][A-Za-z-]{3,}")
SMALL_WORDS = {"and", "or", "of", "the", "a", "an", "in", "on", "for", "to", "with", "by", "at"}
DATE_RE = re.compile(
    r"(?<![\d/.-])(?:\d{1,2}[-/.]\d{1,2}[-/.](?:\d{4}|\d{2})|\d{4}[-/.]\d{1,2}[-/.]\d{1,2})(?![\d/.-])")
NUMBERED = re.compile(r"^\s*(\d{1,3})[.)]\s+\S", re.M)


def _looks_like_heading(text: str) -> bool:
    """Short title-cased lines without sentence punctuation: capitalization is expected there."""
    stripped = text.strip()
    words = stripped.split()
    if not words or len(words) > 10 or stripped[-1] in ".!?;,:":
        return False
    significant = [w for w in words if w[0].isalpha() and w.lower() not in SMALL_WORDS]
    return bool(significant) and all(w[0].isupper() for w in significant)


LIST_MARKER = re.compile(r"^\s*(?:\d{1,3}[.)]|[A-Za-z][.)]|[\u2022\u25aa\u25cf*-])\s+")
ANY_WORD = re.compile(r"[A-Za-z][A-Za-z'-]*")


def _tokens(text: str):
    """Yield words (4+ letters) that are evidence for capitalization style.

    PDF/DOCX units hold many wrapped lines, so each line is treated on its own:
    list markers are stripped, headings and line-initial words (sentence starts) are skipped,
    and words inside Title Case phrases ("Islamic Economic System") are skipped too."""
    for line in text.splitlines():
        line = LIST_MARKER.sub("", line, count=1)
        if not line.strip() or _looks_like_heading(line):
            continue
        words = list(ANY_WORD.finditer(line))
        for i, m in enumerate(words):
            word = m.group()
            if len(word) < 4 or word.isupper():
                continue
            j = m.start() - 1
            while j >= 0 and line[j].isspace():
                j -= 1
            starts_sentence = i == 0 or j < 0 or line[j] in ".!?:"
            if word[0].isupper():
                neighbour_caps = ((i > 0 and words[i - 1].group()[0].isupper()) or
                                  (i + 1 < len(words) and words[i + 1].group()[0].isupper()))
                if starts_sentence or neighbour_caps:
                    continue  # normal sentence capital or part of a Title Case phrase
            yield word


def _date_style(value: str) -> str:
    return "dash" if "-" in value else "slash" if "/" in value else "dot"


def check_consistency(units: list[DocumentUnit]) -> list[Error]:
    errors = []

    # --- Capitalization variants of the same word ---------------------------------------
    variants = defaultdict(lambda: defaultdict(list))
    for u in units:
        if u.kind in TABULAR_KINDS:
            continue
        for word in _tokens(u.text):
            variants[word.lower()][word].append(u.location)
    for key, words in variants.items():
        if len(words) < 2 or len(key) <= 4:
            continue
        canonical = max(words, key=lambda w: len(words[w]))
        for word, locs in words.items():
            if word != canonical:
                errors.append(Error("Inconsistent capitalization", "low", locs[0], word, canonical,
                                    f"'{word}' and '{canonical}' are used for the same term."))

    # --- Mixed numeric date separators ---------------------------------------------------
    date_styles = defaultdict(list)
    for u in units:
        for m in DATE_RE.finditer(u.text):
            date_styles[_date_style(m.group())].append((m.group(), u.location))
    if len(date_styles) > 1:
        main = max(date_styles, key=lambda k: len(date_styles[k]))
        for style, vals in date_styles.items():
            if style != main:
                value, loc = vals[0]
                errors.append(Error("Inconsistent date format", "medium", loc, value,
                                    "Use one date format consistently throughout the document.",
                                    f"Most dates use '{main}' separators, but this one uses '{style}'."))

    # --- Gaps in numbered lists ----------------------------------------------------------
    runs, current = [], []
    for u in units:
        if u.kind in TABULAR_KINDS:
            continue
        for m in NUMBERED.finditer(u.text):
            n = int(m.group(1))
            if current and (n <= current[-1][0] or n > current[-1][0] + 10):
                runs.append(current)
                current = []
            current.append((n, u.location, m.group().strip()))
    if current:
        runs.append(current)
    for run in runs:
        if len(run) < 3:
            continue
        present = {n for n, _, _ in run}
        missing = [n for n in range(run[0][0], run[-1][0] + 1) if n not in present]
        if missing:
            errors.append(Error("Broken numbering", "medium", run[-1][1], run[-1][2],
                                f"Review numbering; missing number(s): {', '.join(map(str, missing))}.",
                                "A gap was found in a numbered sequence."))

    # --- Repeated and near-duplicate sentences ----------------------------------------------
    errors.extend(_repeated_sentences(units))
    return errors


def _repeated_sentences(units, window=40, threshold=0.85):
    """Flag sentences that repeat exactly anywhere, or are almost identical to a nearby sentence."""
    found, exact, recent = [], {}, []
    for u in units:
        if u.kind in TABULAR_KINDS:
            continue
        flat = re.sub(r"\s+", " ", u.text)
        for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z\"\u201c(])", flat):
            sentence = sentence.strip()
            if len(sentence) < 60:
                continue
            norm = re.sub(r"\W+", " ", sentence.lower()).strip()
            words = frozenset(re.findall(r"[a-z]{3,}", norm))
            if norm in exact:
                found.append(Error("Repeated statement", "low", u.location, sentence[:180],
                                   "Remove the repeated statement or explain why it is repeated.",
                                   f"The same sentence already appears at {exact[norm]}."))
                continue
            exact[norm] = u.location
            if len(words) >= 8:
                for prev_loc, prev_words in recent[-window:]:
                    if len(words & prev_words) / len(words | prev_words) >= threshold:
                        found.append(Error("Repeated statement", "low", u.location, sentence[:180],
                                           "Merge or remove the near-duplicate sentence.",
                                           f"Almost identical to a sentence at {prev_loc}."))
                        break
                recent.append((u.location, words))
    return found
