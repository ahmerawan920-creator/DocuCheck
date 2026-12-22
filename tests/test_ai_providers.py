import pytest
from types import SimpleNamespace
from docucheck import config
from docucheck.checkers import ai_checker as ai


def set_keys(monkeypatch, anthropic="", gemini="", provider="", model=""):
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", anthropic)
    monkeypatch.setattr(config, "GEMINI_API_KEY", gemini)
    monkeypatch.setattr(config, "AI_PROVIDER", provider)
    monkeypatch.setattr(config, "GEMINI_MODEL", model)
    ai._auto_model_cache.clear()


def test_provider_selection(monkeypatch):
    set_keys(monkeypatch); assert ai.active_provider() is None
    set_keys(monkeypatch, gemini="g"); assert ai.active_provider() == "gemini"
    set_keys(monkeypatch, anthropic="a", gemini="g"); assert ai.active_provider() == "anthropic"
    set_keys(monkeypatch, anthropic="a", gemini="g", provider="gemini"); assert ai.active_provider() == "gemini"


def test_no_key_raises_clear_error(monkeypatch):
    set_keys(monkeypatch)
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        ai.check_with_ai("text")


def test_model_autopick_prefers_flash_and_skips_non_text():
    models = ["gemini-x-pro", "gemini-x-flash-image", "gemini-x-flash", "gemini-x-flash-lite", "gemini-embedding-1"]
    assert ai.pick_gemini_model(models) == "gemini-x-flash-lite"
    assert ai.pick_gemini_model(["gemini-x-image", "tts-1"]) is None


def test_gemini_review_parses_response_and_never_puts_key_in_url(monkeypatch):
    set_keys(monkeypatch, gemini="SECRET-KEY", model="m1")
    calls = []

    def fake_post(url, headers=None, json=None, timeout=None):
        calls.append((url, headers))
        reply = '```json\n[{"type":"Contradiction","severity":"high","quote":"two","suggestion":"fix","explanation":"e"}]\n```'
        return SimpleNamespace(status_code=200, json=lambda: {"candidates": [{"content": {"parts": [{"text": reply}]}}]})

    monkeypatch.setattr(ai.requests, "post", fake_post)
    out = ai.check_with_ai("one\ntwo\nthree")
    assert [(e.type, e.severity, e.source, e.location) for e in out] == [("Contradiction", "high", "Gemini AI", "Approx. line 2")]
    assert "SECRET-KEY" not in calls[0][0] and calls[0][1]["x-goog-api-key"] == "SECRET-KEY"


def test_gemini_http_error_becomes_finding_without_leaking_key(monkeypatch):
    set_keys(monkeypatch, gemini="SECRET-KEY", model="m1")
    monkeypatch.setattr(ai.requests, "post", lambda *a, **k: SimpleNamespace(
        status_code=403, json=lambda: {"error": {"message": "API key not valid"}}, text=""))
    out = ai.check_with_ai("some text")
    assert out[0].type == "AI review unavailable" and "403" in out[0].text and "SECRET-KEY" not in out[0].text
