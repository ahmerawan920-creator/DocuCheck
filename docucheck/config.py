"""Application configuration and supported file limits."""
from pathlib import Path
import os
from dotenv import load_dotenv

load_dotenv()


def _int_env(name: str, default: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
        return value if value > 0 else default
    except ValueError:
        return default


BASE_DIR = Path(__file__).resolve().parent.parent
MAX_FILE_MB = _int_env("DOCUCHECK_MAX_FILE_MB", 50)
CHUNK_CHARS = _int_env("DOCUCHECK_CHUNK_CHARS", 12000)
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")
# Optional free alternative: Google Gemini (key from https://aistudio.google.com/apikey).
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "").strip()  # empty = auto-pick a text model
AI_PROVIDER = os.getenv("AI_PROVIDER", "").strip().lower()  # "anthropic" | "gemini" | "" (auto)
# Optional: use a remote LanguageTool server instead of downloading/running one locally.
# WARNING: the document text is sent to that server (e.g. https://api.languagetool.org).
LANGUAGETOOL_SERVER = os.getenv("LANGUAGETOOL_SERVER", "").strip()
IGNORE_WORDS_FILE = BASE_DIR / "ignore_words.txt"
SUPPORTED_EXTENSIONS = ["pdf", "docx", "txt", "csv", "xlsx"]
