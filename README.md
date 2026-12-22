# DocuCheck

DocuCheck is a modular Streamlit document-auditing application for PDF, DOCX, TXT, CSV and XLSX files. It combines deterministic pattern checks, LanguageTool grammar/spelling, cross-document consistency checks, Pandas data-quality checks, optional Claude-assisted logical review, and downloadable PDF/CSV reports.

## Features

- PDF, DOCX, TXT, CSV and XLSX parsing
- OCR for scanned PDFs using Tesseract
- Grammar and spelling checks with LanguageTool
- Optional spaCy sentence segmentation helper (`pip install spacy`), with a regex fallback
- Regex checks: repeated words, spacing, punctuation, invalid calendar dates and drafting markers
- Consistency checks: capitalization variants, date styles, numbering gaps and repeated statements
- Data checks: missing values, duplicate rows, numeric outliers and mixed types
- Optional Claude API review, configured through `.env`
- Severity and type filters, progress indicator, extracted-text highlighting
- PDF and CSV report exports
- Light/dark theme toggle

## Screenshots

Add screenshots of the dashboard in this section after running the app. Suggested captures:
1. Light-mode upload dashboard
2. Dark-mode dashboard
3. Findings table and highlighted text
4. PDF report preview

## Windows setup

### 1. Install prerequisites

- Python 3.11 or 3.12 (64-bit). `run_windows.bat` tries 3.12, then 3.11, then any Python 3
- Java runtime (required by LanguageTool)
- Tesseract OCR (optional, for scanned PDFs). Install Tesseract for Windows and add its installation directory to PATH.
- Microsoft Visual C++ build tools may be needed by some Python dependencies on certain machines.

### 2. Open Command Prompt

```bat
cd path\to\docucheck
py -3.11 -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 3. Configure optional Claude AI

Copy `.env.example` to `.env`, then add your own key:

```env
ANTHROPIC_API_KEY=your_real_key_here
ANTHROPIC_MODEL=claude-sonnet-5-5
```

Never upload or commit `.env`. The app works without Claude if the AI option is disabled. API usage may incur charges.

### 4. Run

```bat
streamlit run app.py
```

Streamlit will print a local URL, normally `http://localhost:8501`.

### 5. Run tests

```bat
pytest -q
```

### 6. Create the DOCX sample

```bat
cd samples
python create_sample_docx.py
```

Three sample inputs are supplied: TXT, CSV, and a script that generates DOCX. To test OCR, print `sample_errors.txt` to PDF or scan a page and upload the resulting PDF.

## Important limitations

- "Any document" means the listed supported formats; encrypted/password-protected PDFs and unsupported formats are rejected.
- OCR accuracy depends on scan quality, language packs and Tesseract configuration.
- LanguageTool requires Java and may download/start a local LanguageTool server on first use. It can be slow for large documents.
- spaCy is optional and only used by the `sentence_segments` helper; it is not a grammar proofreader and is not in `requirements.txt`.
- Grammar/spelling checks run on prose (TXT, DOCX, PDF). CSV/XLSX rows are checked by the data-quality rules instead.
- The dark-mode toggle restyles the page and common widgets; the results table keeps Streamlit's own theme. For a full dark theme use Streamlit's menu > Settings > Theme.
- PDF reports use Arial/DejaVu when installed so accented characters render. Right-to-left scripts (Urdu, Arabic) are not shaped correctly by the PDF exporter; use the CSV report for those.
- Quick test: `run_windows.bat` is the easiest way to start; `pytest -q` runs the 29 tests (LanguageTool itself needs Java and internet on first run, so it is not part of the tests).
- Outlier detection is statistical and can flag valid rare values. Review findings before changing source data.
- Date parsing is deliberately conservative; ambiguous date order is not automatically assumed.
- Phone, URL and email validation is context-sensitive. The initial rules flag clear malformed patterns only; they do not prove that a phone number or URL is active.
- The highlighted view is an extracted-text preview, not a pixel-perfect overlay on the original PDF/DOCX.
- The quality score is a simple heuristic based on finding count, not a certified document-quality metric.
- AI review is probabilistic, may miss issues or produce false positives, and sends document excerpts to Anthropic when enabled. Do not send confidential documents unless permitted by your organization's policy.

## Quick start (Windows)

Double-click `run_windows.bat`. It creates `.venv`, installs the requirements and starts the app.

## Architecture

```text
docucheck/
  app.py
  docucheck/
    models.py
    pipeline.py
    config.py
    parsers/
    checkers/
    report/
    utils/
  samples/
  tests/
```

## Future improvements

- Original-layout PDF annotation and downloadable corrected DOCX
- Better language selection and multilingual OCR
- Column-specific schema/type rules for CSV/XLSX
- Cross-sheet formulas and totals reconciliation
- Persistent user accounts and analysis history
- Background jobs for very large files
- Confidence scores and user feedback loop
- Configurable organization-specific style guides


## AI review providers

AI logical review is optional and works with either provider. Put keys only in `.env` (never in code, never in a zip you share):

- `GEMINI_API_KEY` - free tier from Google AI Studio. Text is sent to Google; free-tier data may be used by Google to improve its products.
- `ANTHROPIC_API_KEY` - paid Claude API.

If both exist, set `AI_PROVIDER=gemini` or `anthropic`. `GEMINI_MODEL` is auto-picked when empty; run `python -m docucheck.checkers.ai_checker` to list the models your key can use.
