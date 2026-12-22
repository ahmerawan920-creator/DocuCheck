"""Analysis pipeline shared by the Streamlit app and the tests."""
from docucheck import config
from docucheck.parsers import parse_upload
from docucheck.checkers.patterns import check_patterns
from docucheck.checkers.grammar import check_grammar
from docucheck.checkers.consistency import check_consistency
from docucheck.checkers.data_quality import check_dataframe
from docucheck.checkers.ai_checker import check_with_ai
from docucheck.report.builder import deduplicate, filter_ignored, parse_ignore_words
from docucheck.report.exporters import to_csv, to_pdf


def analyze(uploaded, *, language="en-US", run_grammar=True, run_patterns=True,
            run_consistency=True, run_data=True, run_ai=False, use_ocr=True, progress=None, ignore_words="", grammar_limit=0,
            build_reports=True) -> dict:
    """Parse and check a file. One failing checker never discards the others' results."""
    report = progress or (lambda pct, text: None)
    report(5, "Reading document...")
    parsed = parse_upload(uploaded, use_ocr=use_ocr)
    warnings = list(parsed.warnings)
    report(15, "Document parsed")

    # Each step is (label, fn(sub)); sub(done, total) lets a step report fine-grained progress.
    steps = []
    if run_patterns:
        steps.append(("Pattern checks", lambda sub: check_patterns(parsed.units)))
    if run_grammar:
        def grammar_step(sub):
            units = parsed.units[:grammar_limit] if grammar_limit else parsed.units
            return check_grammar(units, language, progress=sub)
        steps.append(("Grammar and spelling", grammar_step))
    if run_consistency:
        steps.append(("Consistency checks", lambda sub: check_consistency(parsed.units)))
    if run_data and parsed.tables:
        steps.append(("Data quality", lambda sub: [e for name, df in parsed.tables.items()
                                                   for e in check_dataframe(df, name)]))
    if run_ai:
        steps.append(("AI logical review", lambda sub: check_with_ai(parsed.extracted_text)))

    errors = []
    for i, (label, fn) in enumerate(steps):
        def sub(done, total, i=i, label=label):
            text = f"Running {label}: {done}/{total}"
            if label.startswith("Grammar") and config.LANGUAGETOOL_SERVER and total > done:
                text += f" (public server, about {max(1, round((total - done) * 3.6 / 60))} min left)"
            elif label.startswith("Grammar") and not done:
                text = "Starting LanguageTool (first run downloads ~200 MB - watch the terminal)..."
            report(15 + int(70 * (i + done / max(1, total)) / len(steps)), text)
        report(15 + int(70 * i / max(1, len(steps))), f"Running {label}...")
        try:
            errors.extend(fn(sub))
        except Exception as exc:
            warnings.append(f"{label} failed: {exc}")
    errors = filter_ignored(deduplicate(errors), parse_ignore_words(ignore_words))

    report(90, "Building reports...")
    csv_bytes = pdf_bytes = None
    if build_reports:
        csv_bytes = to_csv(errors)
        try:
            pdf_bytes = to_pdf(parsed.filename, errors)
        except Exception as exc:
            warnings.append(f"PDF report could not be generated: {exc}")
    report(100, "Analysis complete")
    return {"parsed": parsed, "errors": errors, "warnings": warnings,
            "csv": csv_bytes, "pdf": pdf_bytes}
