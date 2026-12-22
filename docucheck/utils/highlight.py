"""Safe HTML highlighting for extracted document text."""
import html
import re
from collections import Counter
from docucheck.models import Error


def highlighted_html(text: str, errors: list[Error], limit: int = 150) -> str:
    """Highlight flagged snippets. Matching is done on the raw text and each piece is
    escaped separately, so entities and our own <mark> tags can never be corrupted."""
    wanted = Counter(e.text.strip() for e in errors if e.text and len(e.text.strip()) >= 3)
    snippets = sorted(wanted, key=len, reverse=True)[:limit]
    spans = []
    for snippet in snippets:
        hits = 0
        pattern = re.escape(snippet)
        if re.match(r"\w", snippet[0]):
            pattern = r"(?<!\w)" + pattern
        if re.match(r"\w", snippet[-1]):
            pattern += r"(?!\w)"
        for m in re.finditer(pattern, text, re.I):
            if not any(m.start() < b and m.end() > a for a, b in spans):
                spans.append((m.start(), m.end()))
                hits += 1
                if hits == wanted[snippet]:  # one highlight per finding
                    break
    out, pos = [], 0
    for a, b in sorted(spans):
        out.append(html.escape(text[pos:a]))
        out.append(f'<mark title="Detected issue">{html.escape(text[a:b])}</mark>')
        pos = b
    out.append(html.escape(text[pos:]))
    return "".join(out).replace("\n", "<br>")
