"""Headless Streamlit test: the UI must show the clarifying questions and resume the paused thread."""
import os

import pytest
from streamlit.testing.v1 import AppTest

APP = os.path.join(os.path.dirname(os.path.dirname(__file__)), "app.py")


def _by_label(at, label):
    return next(w for w in at.text_input if w.label == label)


@pytest.fixture
def at(monkeypatch, tmp_path):
    for k in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GOOGLE_API_KEY", "ADZUNA_APP_ID", "ADZUNA_APP_KEY"):
        monkeypatch.setenv(k, "")
    monkeypatch.setenv("MEMORY_PATH", str(tmp_path / "mem.json"))
    app = AppTest.from_file(APP, default_timeout=60)
    app.run()
    return app


def test_defaults_to_mock_without_keys(at):
    assert not at.exception
    assert at.sidebar.toggle[0].value is True


def test_clear_request_renders_brief(at):
    _by_label(at, "Role").set_value("Data Analyst")
    _by_label(at, "Location").set_value("Bangalore")
    next(b for b in at.button if b.label == "Run agent").click().run()
    assert not at.exception
    md = " ".join(m.value for m in at.markdown)
    assert "Talent Market Brief" in md and "Hiring outlook" in md


def test_ambiguous_request_pauses_then_resumes(at):
    _by_label(at, "Role").set_value("Engineer")
    _by_label(at, "Location").set_value("Texas")
    next(b for b in at.button if b.label == "Run agent").click().run()
    assert not at.exception
    assert any("paused" in i.value for i in at.info)                  # the pause is visible to the user
    qs = [w for w in at.text_input if w.key and w.key.startswith("q1_")]
    assert 1 <= len(qs) <= 3
    qs[0].set_value("Software engineer")
    if len(qs) > 1:
        qs[1].set_value("Austin")
    next(b for b in at.button if b.label == "Continue").click().run()   # resumes the SAME thread
    assert not at.exception
    md = " ".join(m.value for m in at.markdown)
    assert "Talent Market Brief" in md and "Austin" in md


def test_plan_approval_pause_in_ui(at):
    at.sidebar.checkbox[0].set_value(True)
    _by_label(at, "Role").set_value("Data Analyst")
    _by_label(at, "Location").set_value("Bangalore")
    next(b for b in at.button if b.label == "Run agent").click().run()
    assert any("search plan" in i.value for i in at.info)
    next(b for b in at.button if b.label == "Approve and fetch").click().run()
    assert not at.exception
    assert "Talent Market Brief" in " ".join(m.value for m in at.markdown)


def test_live_mode_without_keys_stops_with_clear_error(at):
    at.sidebar.toggle[0].set_value(False)
    _by_label(at, "Role").set_value("SDE")
    _by_label(at, "Location").set_value("Pune")
    next(b for b in at.button if b.label == "Run agent").click().run()
    assert at.error and "Cannot run with real data" in at.error[0].value
    assert "Talent Market Brief" not in " ".join(m.value for m in at.markdown)   # no empty brief
