"""Tests for provider abstraction, lazy config, and graceful failure handling."""

from pathlib import Path

from neuroroute.config import Settings
from neuroroute.engine import NeuroRouteEngine
from neuroroute.providers import MockModelProvider
from neuroroute.schemas import ExecutionStatus, ModelTier
from neuroroute.telemetry import TelemetryStore


def test_lightweight_provider_failure_triggers_escalation_to_advanced(tmp_path: Path):
    kb_path = Path(__file__).resolve().parent.parent / "data" / "knowledge_base.json"
    db_path = tmp_path / "fail_test.db"
    settings = Settings(provider="mock", kb_path=str(kb_path), db_path=str(db_path))

    # Lightweight tier fails, advanced tier succeeds
    provider = MockModelProvider(fail_tiers={ModelTier.LIGHTWEIGHT})
    engine = NeuroRouteEngine(settings=settings, provider=provider, telemetry=TelemetryStore(db_path))

    res = engine.run("What is the capital of France?")
    assert res.status == ExecutionStatus.ESCALATED
    assert len(res.escalations) == 1
    assert "Paris" in res.final_answer
    assert any("n_lightweight failed" in f for f in res.failures)


def test_total_provider_failure_does_not_crash_engine(tmp_path: Path):
    kb_path = Path(__file__).resolve().parent.parent / "data" / "knowledge_base.json"
    db_path = tmp_path / "total_fail.db"
    settings = Settings(provider="mock", kb_path=str(kb_path), db_path=str(db_path))

    provider = MockModelProvider(fail_tiers={ModelTier.LIGHTWEIGHT, ModelTier.ADVANCED})
    engine = NeuroRouteEngine(settings=settings, provider=provider, telemetry=TelemetryStore(db_path))

    res = engine.run("What is the capital of France?")
    assert res.status == ExecutionStatus.FAILED
    assert len(res.failures) >= 1
    assert "Unable to complete model inference" in res.final_answer


def test_missing_api_key_handled_gracefully_for_groq():
    settings = Settings(provider="groq")
    # Ensure no key in env for this test
    import os

    prev = os.environ.pop("GROQ_API_KEY", None)
    try:
        from neuroroute.providers import GroqProvider
        from neuroroute.schemas import ModelRequest

        provider = GroqProvider(Settings(provider="groq", max_retries=0))
        resp = provider.generate(ModelRequest(prompt="Hi"), model_id="llama-3.1-8b-instant")
        assert resp.success is False
        assert "GROQ_API_KEY" in (resp.error or "")
    finally:
        if prev is not None:
            os.environ["GROQ_API_KEY"] = prev
