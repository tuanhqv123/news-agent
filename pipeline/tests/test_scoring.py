"""Unit tests for observability.scoring (run_config + push_scores).

Run: cd pipeline && python -m pytest -q -k scoring
"""

from __future__ import annotations

import newsagent.observability.scoring as scoring


def test_run_config_no_callbacks_when_langfuse_disabled(monkeypatch):
    # No handler -> config carries only run_name + tags, never a callbacks key.
    monkeypatch.setattr(scoring, "langfuse_handler", lambda: None)

    cfg = scoring.run_config("synthesis")
    assert cfg["run_name"] == "synthesis"
    assert cfg["tags"] == ["synthesis"]
    assert "callbacks" not in cfg


def test_run_config_custom_tags():
    cfg = scoring.run_config("chat", tags=["chat", "rag"])
    assert cfg["run_name"] == "chat"
    assert cfg["tags"] == ["chat", "rag"]


def test_run_config_adds_callbacks_when_handler_present(monkeypatch):
    sentinel = object()
    monkeypatch.setattr(scoring, "langfuse_handler", lambda: sentinel)

    cfg = scoring.run_config("clustering")
    assert cfg["callbacks"] == [sentinel]


class _FakeSettings:
    """settings.langfuse_enabled is a read-only property on the real object, so
    stand in a stub whose flag we can flip directly."""

    def __init__(self, enabled: bool):
        self.langfuse_enabled = enabled
        self.langfuse_public_key = "pk" if enabled else ""
        self.langfuse_secret_key = "sk" if enabled else ""
        self.langfuse_host = ""


def test_push_scores_noop_when_disabled(monkeypatch):
    # When langfuse is disabled, push_scores must not touch the client at all.
    monkeypatch.setattr(scoring, "settings", _FakeSettings(enabled=False))

    called = {"client": False}

    def _boom():
        called["client"] = True
        raise AssertionError("_client should not be called when disabled")

    monkeypatch.setattr(scoring, "_client", _boom)

    # Should simply return None and never resolve a client.
    assert scoring.push_scores({"faithfulness": 0.9}) is None
    assert called["client"] is False


def test_push_scores_pushes_numeric_and_skips_none(monkeypatch):
    monkeypatch.setattr(scoring, "settings", _FakeSettings(enabled=True))
    monkeypatch.setattr(scoring, "current_trace_id", lambda: "trace-123")

    calls = []

    class _FakeClient:
        def score(self, **kwargs):
            calls.append(kwargs)

    monkeypatch.setattr(scoring, "_client", lambda: _FakeClient())

    scoring.push_scores(
        {"faithfulness": 0.8, "writing_quality": None, "originality": 0.5},
        comment="published",
    )

    names = {c["name"]: c for c in calls}
    assert "writing_quality" not in names  # None skipped
    assert names["faithfulness"]["value"] == 0.8
    assert names["faithfulness"]["data_type"] == "NUMERIC"
    assert names["faithfulness"]["trace_id"] == "trace-123"
    assert names["faithfulness"]["comment"] == "published"
    assert names["originality"]["value"] == 0.5
