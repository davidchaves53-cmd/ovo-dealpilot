"""Keep tests independent of any local settings.json or database."""
import pytest


@pytest.fixture(autouse=True)
def _isolated_settings(tmp_path, monkeypatch):
    monkeypatch.setenv("DEALPILOT_SETTINGS", str(tmp_path / "settings.json"))
    monkeypatch.delenv("DEALPILOT_LLM_PROVIDER", raising=False)
    import llm
    monkeypatch.setattr(llm, "RETRY_DELAY_S", 0)  # no real pauses when tests simulate outages
