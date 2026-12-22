import pandas as pd
from types import SimpleNamespace
from docucheck.models import DocumentUnit, Error
from docucheck.checkers.patterns import check_patterns
from docucheck.checkers.consistency import check_consistency
from docucheck.checkers.data_quality import check_dataframe
from docucheck.checkers.grammar import classify_match
from docucheck.checkers.ai_checker import parse_items, _chunks
from docucheck.report.builder import deduplicate, quality_score
from docucheck.report.exporters import to_csv, to_pdf
from docucheck.utils.highlight import highlighted_html


def types(errors):
    return {e.type for e in errors}


# ---- patterns ----
def test_duplicate_word_detected():
    assert "Duplicate word" in types(check_patterns([DocumentUnit("This is is a sample.", "Line 1")]))

def test_valid_double_words_not_flagged():
    assert not check_patterns([DocumentUnit("I know that that is true and he had had enough.", "L")])

def test_extra_spaces_detected():
    assert "Extra spaces" in types(check_patterns([DocumentUnit("Hello  world.", "Line 1")]))

def test_leading_indentation_and_ellipsis_ignored():
    assert not check_patterns([DocumentUnit("    Indented text... and wait ...", "L")])

def test_invalid_date_detected():
    assert "Invalid date" in types(check_patterns([DocumentUnit("Meeting: 31/02/2026", "Line 1")]))

def test_invalid_iso_date_detected():
    assert "Invalid date" in types(check_patterns([DocumentUnit("On 2026-13-45 we met.", "L")]))

def test_valid_dates_and_phone_not_flagged():
    assert not check_patterns([DocumentUnit("Due 15/03/2026, 2026-12-20, 03-15-2026. Call 0300-12-3456.", "L")])

def test_url_query_not_flagged_as_missing_space():
    assert not check_patterns([DocumentUnit("See http://a.com/x?a=1,b for details.", "L")])

def test_bad_email_detected():
    assert "Invalid email" in types(check_patterns([DocumentUnit("Mail support..x@example.com", "L")]))

def test_duplicate_suppression():
    e = DocumentUnit("This is is wrong.", "Line 1")
    assert len(deduplicate(check_patterns([e, e]))) == 1


# ---- consistency ----
def test_numbering_gap():
    units = [DocumentUnit("1. Intro", "Line 1"), DocumentUnit("2. Scope", "Line 2"),
             DocumentUnit("4. Result", "Line 3")]
    assert "Broken numbering" in types(check_consistency(units))

def test_separate_numbered_lists_not_flagged():
    units = [DocumentUnit(t, f"L{i}") for i, t in enumerate(
        ["1. a", "2. b", "3. c", "1. x", "2. y", "3. z"])]
    assert "Broken numbering" not in types(check_consistency(units))

def test_sentence_start_capital_not_flagged():
    units = [DocumentUnit("There is a problem here.", "L1"), DocumentUnit("I think there is another one.", "L2")]
    assert "Inconsistent capitalization" not in types(check_consistency(units))

def test_real_capitalization_inconsistency_flagged():
    units = [DocumentUnit("We use Python daily at work.", "L1"), DocumentUnit("We love python for scripts.", "L2"),
             DocumentUnit("Our team loves Python too.", "L3")]
    errs = [e for e in check_consistency(units) if e.type == "Inconsistent capitalization"]
    assert errs and errs[0].text == "python"

def test_version_numbers_not_dates():
    units = [DocumentUnit("Released on 2026-01-02", "L1"), DocumentUnit("Version 1.2.3 on 10.0.1.5", "L2")]
    assert "Inconsistent date format" not in types(check_consistency(units))

def test_mixed_date_styles_flagged():
    units = [DocumentUnit("On 2026-01-02 and 2026-02-03", "L1"), DocumentUnit("Also 02/03/2026", "L2")]
    assert "Inconsistent date format" in types(check_consistency(units))


# ---- data quality ----
def test_csv_text_columns_get_outlier_and_mixed_checks():
    df = pd.DataFrame({"age": ["21", "22", "21", None, "twenty"], "score": ["88", "91", "88", "900", "75"]},
                      dtype=object)
    found = types(check_dataframe(df, "CSV"))
    assert {"Missing values", "Mixed data types", "Potential outlier"} <= found

def test_clean_frame_has_no_findings():
    df = pd.DataFrame({"a": [1, 2, 3, 4, 5], "b": list("vwxyz")})
    assert check_dataframe(df) == []

def test_duplicate_rows():
    df = pd.DataFrame({"a": ["x", "x", "y"], "b": ["1", "1", "2"]})
    assert "Duplicate rows" in types(check_dataframe(df))


# ---- grammar / ai helpers ----
def test_spelling_classified_correctly():
    m = SimpleNamespace(ruleId="MORFOLOGIK_RULE_EN_US", ruleIssueType="misspelling", category="TYPOS")
    assert classify_match(m) == ("Spelling", "medium")
    uk = SimpleNamespace(ruleId="MORFOLOGIK_RULE_EN_US", ruleIssueType="misspelling", category="TYPOS",
                         message="Possible spelling mistake. ‘labour’ is British English.")
    assert classify_match(uk) == ("Spelling (regional variant)", "low")
    g = SimpleNamespace(ruleId="SUBJECT_VERB_AGREEMENT", ruleIssueType="grammar", category="GRAMMAR")
    assert classify_match(g) == ("Grammar", "high")

def test_parse_items_tolerates_fences_and_prose():
    raw = 'Here you go:\n```json\n[{"type":"x","quote":"q"}, "junk"]\n```'
    assert parse_items(raw) == [{"type": "x", "quote": "q"}]
    assert parse_items("no json") == [] and parse_items("[broken") == []

def test_chunks_cover_whole_text():
    text = "line one\n" * 100
    assert "".join(c for c, _ in _chunks(text, 120)) == text


# ---- highlight / exports ----
def test_highlight_never_breaks_html():
    out = highlighted_html("Tom & Jerry mark the issue", [Error("t", "low", "L", "amp", "x"),
                                                          Error("t", "low", "L", "mark", "x"),
                                                          Error("t", "low", "L", "issue", "x")])
    assert "&amp;<mark" not in out and "<mark title=\"Detected issue\">mark</mark>" in out
    assert out.count("<mark") == out.count("</mark>") == 2

def test_csv_formula_injection_neutralised():
    csv = to_csv([Error("t", "low", "L", "=HYPERLINK(\"x\")", "+1")]).decode("utf-8-sig")
    assert "'=HYPERLINK" in csv and "'+1" in csv

def test_pdf_handles_long_and_markup_text():
    pdf = to_pdf("a<b>.txt", [Error("t", "low", "L", "<b>" + "x" * 900 + "&", "s"), Error("t", "high", "L", "ñ é ü", "s")])
    assert pdf.startswith(b"%PDF")

def test_quality_score_bounds_and_length_normalisation():
    assert quality_score([]) == 100
    assert quality_score([Error("t", "high", "L", "x", "s")] * 40) == 0
    few = [Error("t", "medium", "L", "x", "s")] * 20
    assert quality_score(few, 5000) > quality_score(few, 200) > 0


def test_ignore_list_filters_names_and_loanwords():
    from docucheck.report.builder import parse_ignore_words, filter_ignored
    words = parse_ignore_words("# c\nzakat, Riba\nqard hasan", "ahmer")
    errs = [Error("Spelling", "medium", "L", t, "s") for t in
            ("zakat", "RIBA", "Qard-e-Hasan", "al-Nasiyah", "recieve")]
    errs.append(Error("Grammar", "high", "L", "zakat", "s"))
    kept = [e.text for e in filter_ignored(errs, words | {"nasiyah"})]
    assert kept == ["recieve", "zakat"]  # only real typo + the non-spelling finding remain


# ---- grammar: remote-server piece splitting ----
def test_pieces_cover_text_and_respect_limit():
    from docucheck.checkers.grammar import _pieces
    text = ("word " * 2000).strip()
    parts = list(_pieces(text, 3500))
    assert "".join(p for _, p in parts) == text
    assert all(len(p) <= 3500 for _, p in parts)
    assert all(text[o:o + len(p)] == p for o, p in parts)

def test_grammar_uses_fake_tool_and_skips_rows(monkeypatch):
    import language_tool_python
    from docucheck.checkers import grammar
    from docucheck.models import DocumentUnit
    class Fake:
        def __init__(self, *a, **k): pass
        def check(self, text):
            return [SimpleNamespace(offset=5, errorLength=3, replacements=["are"], message="m",
                                    ruleId="MORFOLOGIK_RULE_EN_US", ruleIssueType="misspelling", category="TYPOS")]
        def close(self): pass
    monkeypatch.setattr(language_tool_python, "LanguageTool", Fake)
    out = grammar.check_grammar([DocumentUnit("This ixx wrong", "L1"), DocumentUnit("a: bcd", "R", "row")])
    assert [(e.type, e.text, e.location) for e in out] == [("Spelling", "ixx", "L1")]


def test_wrapped_pdf_page_with_headings_has_no_capitalization_noise():
    page = ("1. Basic Concepts of the Islamic Economic System\n"
            "The Islamic economic system is based on divine guidance. Its main\n"
            "concepts are:\n"
            "c) Private ownership with limits. Islam recognizes private property.\n"
            "Distribution of wealth in Islamic Economics, Means of\n"
            "Distribution of wealth in Islamic Economics matters.\n"
            "2. Means of Distribution of Wealth in Islamic Economics\n"
            "Types of Riba\n"
            "\u2022 Mudarabah: one party supplies capital and mudarabah is shared.\n")
    assert "Inconsistent capitalization" not in types(check_consistency([DocumentUnit(page, "Page 1")]))


def test_grammar_reports_progress_and_retries_rate_limit(monkeypatch):
    import language_tool_python
    from docucheck.checkers import grammar
    monkeypatch.setattr(grammar, "LANGUAGETOOL_SERVER", "https://example.test")
    monkeypatch.setattr(grammar.time, "sleep", lambda s: None)
    state = {"calls": 0}

    class Fake:
        def __init__(self, *a, **k): pass
        def check(self, text):
            state["calls"] += 1
            if state["calls"] == 1:
                raise RuntimeError("HTTP 429 Too Many Requests")
            return []
        def close(self): pass
    monkeypatch.setattr(language_tool_python, "LanguageTool", Fake)
    seen = []
    units = [DocumentUnit("First page text here.", "Page 1"), DocumentUnit("Second page text here.", "Page 2")]
    out = grammar.check_grammar(units, progress=lambda d, t: seen.append((d, t)))
    assert out == [] and seen[0] == (0, 1) and seen[-1] == (1, 1) and state["calls"] == 2


# ---- PDF artifacts, sentence duplicates, repeated-word filter ----
def test_clean_pdf_text_removes_layout_artifacts():
    from docucheck.parsers.pdf_parser import clean_pdf_text
    raw = "iv\nThe anomaly-\ndetection  system   works. \nSecond line\n42"
    assert clean_pdf_text(raw) == "The anomaly-detection system works.\nSecond line"
    assert clean_pdf_text("42") == "42"  # a page that only has a number is left alone

def test_heading_then_same_word_not_duplicate_but_real_duplicate_is():
    heading = check_patterns([DocumentUnit("6.4 SYSTEM INTEGRATION\nIntegration testing checks parts.", "L")])
    assert "Duplicate word" not in types(heading)
    real = check_patterns([DocumentUnit("Chronos-Traffic traffic forecasting is used.", "L")])
    assert "Duplicate word" in types(real)

def test_near_duplicate_sentences_found_across_wrapped_lines():
    a = ("The Road Anomaly Detection Portion of the system uses a MobileNetV2 based CNN to classify images of the\n"
         "road into three categories: Accident, Flooded and Normal.")
    b = ("The Road Anomaly Detection Portion of the system is based on MobileNetV2 based CNN to classify images of\n"
         "roads into three categories: Accident, Flooded and Normal.")
    out = check_consistency([DocumentUnit(a, "Page 1"), DocumentUnit(b, "Page 2")])
    assert "Repeated statement" in types(out)

def test_frequent_unknown_words_hidden_rare_typos_kept():
    from docucheck.report.builder import filter_repeated_spelling
    text = "Streamlit " * 6 + "and a typo ANAMOLY here"
    errs = [Error("Spelling", "medium", "L", "Streamlit", "s"), Error("Spelling", "medium", "L", "ANAMOLY", "s")]
    assert [e.text for e in filter_repeated_spelling(errs, text, 5)] == ["ANAMOLY"]


# ---- regressions ----
def test_remote_batches_map_back_to_the_right_line(monkeypatch):
    import language_tool_python
    from docucheck.checkers import grammar
    monkeypatch.setattr(grammar, "LANGUAGETOOL_SERVER", "https://example.test")
    monkeypatch.setattr(grammar.time, "sleep", lambda s: None)
    calls = []

    class Fake:
        def __init__(self, *a, **k): pass
        def check(self, text):
            calls.append(text)
            return [SimpleNamespace(offset=text.index("teh"), errorLength=3, replacements=["the"], message="m",
                                    ruleId="X", ruleIssueType="misspelling", category="TYPOS")]
        def close(self): pass
    monkeypatch.setattr(language_tool_python, "LanguageTool", Fake)
    out = grammar.check_grammar([DocumentUnit("All good here.", "Line 1"), DocumentUnit("Fix teh word.", "Line 2")])
    assert len(calls) == 1 and [(e.location, e.text) for e in out] == [("Line 2", "teh")]


def test_csv_row_numbers_survive_blank_lines():
    from docucheck.parsers.data_parser import parse_csv
    units = parse_csv(b"\na,b\n1,2\n\n3,4\n", "x.csv").units
    assert [u.location for u in units if u.kind == "row"] == ["Row 3", "Row 5"]


def test_ai_reply_with_trailing_brackets():
    assert parse_items('[{"type":"x"}] see section [2]') == [{"type": "x"}]


def test_bare_domain_not_flagged():
    assert not check_patterns([DocumentUnit("Visit example.com/a?x=1,b now", "L")])


def test_each_finding_gets_its_own_highlight():
    errs = [Error("S", "low", f"L{i}", "teh", "the") for i in (1, 2)]
    assert highlighted_html("teh cat teh dog", errs).count("<mark") == 2
