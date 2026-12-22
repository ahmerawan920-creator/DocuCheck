"""DocuCheck Streamlit application."""
import html
from pathlib import Path
from string import Template
import streamlit as st
import pandas as pd
from docucheck.config import MAX_FILE_MB, SUPPORTED_EXTENSIONS, LANGUAGETOOL_SERVER, IGNORE_WORDS_FILE
from docucheck.checkers.ai_checker import active_provider
from docucheck.models import Error
from docucheck.pipeline import analyze
from docucheck.report.builder import summary, quality_score, parse_ignore_words, filter_ignored, filter_repeated_spelling, filter_names_and_terms
from docucheck.report.exporters import to_csv, to_pdf
from docucheck.utils.highlight import highlighted_html

st.set_page_config(page_title="DocuCheck | Check. Fix. Improve.", page_icon="📄", layout="wide")

if "dark_mode" not in st.session_state:
    st.session_state.dark_mode = False
dark = st.session_state.dark_mode


@st.cache_data(show_spinner=False)
def build_reports(filename: str, rows: list):
    errors = [Error(**r) for r in rows]
    try:
        pdf = to_pdf(filename, errors)
    except Exception:
        pdf = None
    return to_csv(errors), pdf


def read_ignore_file() -> str:
    try:
        return IGNORE_WORDS_FILE.read_text(encoding="utf-8") if IGNORE_WORDS_FILE.exists() else ""
    except OSError:
        return ""


CSS = Template("""
<style>
.stApp, [data-testid="stHeader"] {background:$bg; color:$fg;}
.block-container {padding-top:1.5rem; max-width:1500px;}
[data-testid="stSidebar"] {background:$side;}
h1,h2,h3,h4,p,label,li {color:$fg;}
[data-testid="stMarkdownContainer"] h1, [data-testid="stMarkdownContainer"] h2,
[data-testid="stMarkdownContainer"] h3, [data-testid="stMarkdownContainer"] h4 {color:$fg !important;}
[data-testid="stToolbar"], [data-testid="stToolbar"] * {color:$fg !important;}
[data-testid="stAlert"], [data-testid="stAlert"] * {color:#1f2937 !important;}
[data-testid="stMetricValue"], [data-testid="stMetricLabel"], [data-testid="stMetricLabel"] p,
[data-testid="stWidgetLabel"] p, [data-testid="stCaptionContainer"], [data-testid="stCheckbox"] p,
[data-testid="stToggle"] p {color:$fg !important;}
div[data-baseweb="select"] > div {background:$panel; color:$fg;}
[data-testid="stFileUploaderDropzone"] {background:$panel;}
.doc-card {background:$panel;border:1px solid $border;border-radius:18px;padding:18px 20px;margin:8px 0;}
.metric {font-size:28px;font-weight:800;color:$fg;}
.subtle {color:$muted;font-size:13px;}
mark {background:#ffe08a;color:#25213d;padding:2px 3px;border-radius:3px;}
</style>
""").substitute(
    bg="#0b1020" if dark else "#f5f6ff", panel="#151d35" if dark else "#ffffff",
    fg="#eef2ff" if dark else "#17183b", muted="#aab4d0" if dark else "#626987",
    side="#10172b" if dark else "#eeefff", border="#303b5b" if dark else "#e1e4fb")
st.markdown(CSS, unsafe_allow_html=True)

with st.sidebar:
    st.markdown("## 📄 DocuCheck")
    st.caption("Check. Fix. Improve.")
    st.toggle("🌙 Dark mode", key="dark_mode")
    st.divider()
    st.markdown("### Analysis settings")
    language = st.selectbox("LanguageTool language", ["en-US", "en-GB", "en"], index=0)
    run_grammar = st.checkbox("Grammar & spelling", True)
    run_patterns = st.checkbox("Pattern rules", True)
    run_consistency = st.checkbox("Consistency checks", True)
    run_data = st.checkbox("Data quality (CSV/XLSX)", True)
    run_ai = st.checkbox("AI logical review (optional)", False)
    use_ocr = st.checkbox("OCR scanned PDFs", True)
    hide_repeated = st.number_input("Hide 'misspelled' words that appear N+ times (0 = off)", min_value=0, value=5,
                                    help="Frequent unknown words are usually names or technical terms, not typos.")
    grammar_limit = st.number_input("Grammar: only first N pages/lines (0 = all)", min_value=0, value=0, step=10,
                                    help="Handy for a quick test of a long report on the slow public server.")
    ignore_text = st.text_area("Words to ignore (spelling)", placeholder="amanah, zakat, Ahmer",
                               help="Names and loanwords that are correct. Separate with commas or new lines. "
                                    "Words in ignore_words.txt are always ignored. Takes effect immediately.")
    st.caption(f"Maximum upload: {MAX_FILE_MB} MB")
    if run_grammar and LANGUAGETOOL_SERVER:
        st.caption("Grammar uses a remote LanguageTool server: text is sent online and checks are slower (rate limited).")
    if run_ai:
        provider = active_provider()
        if provider is None:
            st.warning("Add GEMINI_API_KEY (free) or ANTHROPIC_API_KEY to .env to enable AI review.")
        elif provider == "gemini":
            st.caption("AI review uses Gemini. Document text is sent to Google; on the free tier Google may "
                       "use it to improve its products. Avoid private documents.")
        else:
            st.caption("AI review uses Claude. Document text is sent to Anthropic.")

st.markdown("# Document Overview")
st.markdown("<p class='subtle'>Upload a document and inspect language, consistency and data-quality findings.</p>",
            unsafe_allow_html=True)

uploaded = st.file_uploader("Upload your document", type=SUPPORTED_EXTENSIONS,
                            help="Supported: PDF, DOCX, TXT, CSV, XLSX")
file_key = uploaded.file_id if uploaded else None

if uploaded:
    if uploaded.size > MAX_FILE_MB * 1024 * 1024:
        st.error(f"File exceeds the {MAX_FILE_MB} MB limit.")
        st.stop()
    st.markdown(f"<div class='doc-card'>📎 <b>{html.escape(uploaded.name)}</b> · {uploaded.size/1024:.1f} KB</div>",
                unsafe_allow_html=True)
    if st.button("🔍 Analyze document", type="primary", width="stretch"):
        bar = st.progress(0, text="Reading document…")
        try:
            result = analyze(uploaded, language=language, run_grammar=run_grammar,
                             run_patterns=run_patterns, run_consistency=run_consistency,
                             run_data=run_data, run_ai=run_ai, use_ocr=use_ocr, build_reports=False,
                             grammar_limit=int(grammar_limit),
                             progress=lambda pct, text: bar.progress(pct, text=text))
            result["key"] = file_key
            st.session_state.analysis = result
        except Exception as exc:
            st.session_state.pop("analysis", None)
            bar.empty()
            st.error(f"Analysis failed: {exc}")
            st.stop()
        bar.empty()

analysis = st.session_state.get("analysis")
# Only show results that belong to the file currently uploaded (no stale results).
if analysis and analysis.get("key") == file_key and file_key is not None:
    parsed = analysis["parsed"]
    ignore = parse_ignore_words(read_ignore_file(), ignore_text)
    errors = filter_repeated_spelling(filter_ignored(analysis["errors"], ignore),
                                      parsed.extracted_text, int(hide_repeated))
    errors = filter_names_and_terms(errors, parsed.extracted_text)
    hidden = len(analysis["errors"]) - len(errors)
    stats = summary(errors)
    st.divider()
    st.markdown("## Analysis results")
    for warning in analysis["warnings"]:
        st.warning(warning)
    a, b, c, d = st.columns(4)
    a.metric("Total findings", stats["total"])
    b.metric("High severity", stats["by_severity"]["high"])
    c.metric("Medium severity", stats["by_severity"]["medium"])
    d.metric("Low severity", stats["by_severity"]["low"])
    left, right = st.columns([1.5, 1])
    with left:
        st.markdown("### Findings by type")
        if stats["by_type"]:
            chart = pd.DataFrame({"Issue type": list(stats["by_type"].keys()),
                                  "Count": list(stats["by_type"].values())}).set_index("Issue type")
            st.bar_chart(chart)
        else:
            st.success("No findings were returned by the enabled checks.")
    with right:
        st.markdown("### File quality snapshot")
        st.markdown(f"<div class='doc-card'><div class='metric'>{quality_score(errors, len(parsed.extracted_text.split()))}/100</div>"
                    "<div class='subtle'>Heuristic score (severity-weighted), not a certified quality rating</div></div>",
                    unsafe_allow_html=True)

    if hidden:
        st.caption(f"{hidden} spelling finding(s) hidden (ignore list, frequent words, names and technical terms).")
    flagged = sorted({e.text.strip() for e in errors if e.type == "Spelling"}, key=str.lower)
    if flagged:
        with st.expander(f"Spelling: {len(flagged)} flagged word(s). Names or loanwords? Copy them to the ignore list"):
            st.code(", ".join(flagged), language=None)

    st.markdown("### Detected issues")
    if errors:
        types = ["All"] + sorted({e.type for e in errors})
        chosen = st.selectbox("Filter by issue type", types)
        severity = st.selectbox("Filter by severity", ["All", "high", "medium", "low"])
        shown = [e for e in errors if (chosen == "All" or e.type == chosen) and
                 (severity == "All" or e.severity == severity)]
        st.dataframe(pd.DataFrame([e.to_dict() for e in shown]), width="stretch", hide_index=True)
    else:
        st.info("No errors found by the selected checks. This does not guarantee the document is error-free.")

    st.markdown("### Highlighted extracted text")
    st.caption("Highlights show matching extracted snippets. Original page layout is not modified.")
    st.markdown(f"<div class='doc-card' style='max-height:420px;overflow:auto;line-height:1.8'>"
                f"{highlighted_html(parsed.extracted_text[:60000], errors)}</div>", unsafe_allow_html=True)

    stem = Path(parsed.filename).stem
    csv_bytes, pdf_bytes = build_reports(parsed.filename, [e.to_dict() for e in errors])
    x, y = st.columns(2)
    with x:
        st.download_button("⬇️ Download CSV report", csv_bytes, file_name=f"{stem}_docucheck_report.csv",
                           mime="text/csv", width="stretch")
    with y:
        if pdf_bytes:
            st.download_button("⬇️ Download PDF report", pdf_bytes, file_name=f"{stem}_docucheck_report.pdf",
                               mime="application/pdf", width="stretch")
else:
    st.markdown("""
    <div class="doc-card">
      <h3>✨ What DocuCheck reviews</h3>
      <p>Spelling · Grammar · Punctuation · Repeated words · Date formats · Numbering ·
      Terminology consistency · Missing values · Duplicate rows · Potential outliers ·
      Optional AI-assisted logical review</p>
    </div>
    """, unsafe_allow_html=True)
