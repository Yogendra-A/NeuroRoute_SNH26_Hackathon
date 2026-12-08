"""Tests for SQLite telemetry persistence and adaptive-vs-baseline comparison."""

from pathlib import Path

from benchmarks.evaluate import run_benchmark
from neuroroute.config import Settings
from neuroroute.engine import NeuroRouteEngine
from neuroroute.telemetry import TelemetryStore


def test_telemetry_persists_and_aggregates_runs(tmp_path: Path):
    kb_path = Path(__file__).resolve().parent.parent / "data" / "knowledge_base.json"
    db_path = tmp_path / "telemetry.db"
    settings = Settings(provider="mock", kb_path=str(kb_path), db_path=str(db_path))
    store = TelemetryStore(db_path)
    engine = NeuroRouteEngine(settings=settings, telemetry=store)

    adaptive_res, baseline_res = engine.compare("What is the capital of France?", persist=True)

    fetched = store.get_run(adaptive_res.run_id)
    assert fetched is not None
    assert fetched.run_id == adaptive_res.run_id
    assert fetched.query == "What is the capital of France?"

    runs = store.list_runs(limit=10)
    assert len(runs) == 2

    stats = store.get_summary_stats()
    assert "adaptive" in stats
    assert "baseline" in stats
    assert stats["adaptive"]["run_count"] == 1
    assert stats["baseline"]["run_count"] == 1
    assert adaptive_res.estimated_cost_usd < baseline_res.estimated_cost_usd


def test_benchmark_adaptive_outperforms_fixed_baseline_on_cost_and_calls():
    report = run_benchmark(persist=False)
    summary = report["summary"]

    assert summary["adaptive"]["total_queries"] == 25
    assert summary["baseline"]["total_queries"] == 25
    assert summary["adaptive"]["correct_count"] >= summary["baseline"]["correct_count"]
    assert summary["adaptive"]["total_model_calls"] < summary["baseline"]["total_model_calls"]
    assert summary["adaptive"]["total_cost_usd"] < summary["baseline"]["total_cost_usd"]
