from pathlib import Path
from docucheck import config
from docucheck.pipeline import analyze

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


class Upload:
    def __init__(self, path):
        self.name, self._data = path.name, path.read_bytes()
    def getvalue(self):
        return self._data


def run(name, **kw):
    return analyze(Upload(SAMPLES / name), run_grammar=False, **kw)


def test_txt_sample():
    found = {e.type for e in run("sample_errors.txt")["errors"]}
    assert {"Duplicate word", "Invalid date", "Invalid email", "Unresolved marker", "Broken numbering"} <= found

def test_csv_sample_finds_all_data_problems():
    r = run("sample_errors.csv")
    found = {e.type for e in r["errors"]}
    assert {"Missing values", "Duplicate rows", "Mixed data types", "Potential outlier"} <= found
    assert r["pdf"].startswith(b"%PDF") and r["csv"]

def test_ai_failure_does_not_discard_other_results(monkeypatch):
    # Ignore any real keys in .env, so this test never calls a real AI service.
    for name in ("ANTHROPIC_API_KEY", "GEMINI_API_KEY", "AI_PROVIDER"):
        monkeypatch.setattr(config, name, "")
    r = run("sample_errors.txt", run_ai=True)  # no API key configured
    assert r["errors"] and any("AI logical review" in w for w in r["warnings"])
