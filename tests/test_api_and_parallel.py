"""Tests for bounded parallel graph execution and FastAPI endpoints."""

from pathlib import Path

from neuroroute.api import create_app
from neuroroute.config import Settings
from fastapi.testclient import TestClient


def _make_client(tmp_path: Path) -> TestClient:
    kb_path = Path(__file__).resolve().parent.parent / "data" / "knowledge_base.json"
    db_path = tmp_path / "api_test.db"
    settings = Settings(provider="mock", kb_path=str(kb_path), db_path=str(db_path))
    app = create_app(settings=settings)
    return TestClient(app)


def test_parallel_evidence_nodes_execute_and_converge(tmp_path: Path):
    client = _make_client(tmp_path)
    resp = client.post(
        "/api/infer",
        json={
            "query": "Explain how NeuroRoute tiered routing reduces cost and calculate 800 * 0.25",
            "mode": "adaptive",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "n_retrieval" in data["executed_nodes"]
    assert "n_calculator" in data["executed_nodes"]
    assert "n_synthesis" in data["executed_nodes"]
    assert "200" in data["final_answer"]
    # Both retrieval and calculator point to n_synthesis (parallel fan-out/fan-in)
    edges = data["graph"]["edges"]
    assert any(e["source"] == "n_retrieval" and e["target"] == "n_synthesis" for e in edges)
    assert any(e["source"] == "n_calculator" and e["target"] == "n_synthesis" for e in edges)


def test_streaming_endpoint_emits_events(tmp_path: Path):
    client = _make_client(tmp_path)
    with client.stream(
        "POST",
        "/api/infer/stream",
        json={"query": "What is the capital of France?", "mode": "adaptive"},
    ) as resp:
        assert resp.status_code == 200
        body = "".join(resp.iter_text())
    assert '"type": "graph_built"' in body
    assert '"type": "node_completed"' in body
    assert '"type": "completed"' in body


def test_runs_stats_benchmark_and_settings_endpoints(tmp_path: Path):
    client = _make_client(tmp_path)
    r_infer = client.post("/api/infer", json={"query": "Hello", "mode": "adaptive"})
    assert r_infer.status_code == 200
    run_id = r_infer.json()["run_id"]

    r_runs = client.get("/api/runs")
    assert r_runs.status_code == 200
    assert len(r_runs.json()["runs"]) == 1

    r_detail = client.get(f"/api/runs/{run_id}")
    assert r_detail.status_code == 200
    assert r_detail.json()["run_id"] == run_id

    r_bench = client.post("/api/benchmark/run")
    assert r_bench.status_code == 200
    assert r_bench.json()["data_mode"] == "simulated"
    assert r_bench.json()["summary"]["adaptive"]["total_queries"] == 25

    r_set = client.get("/api/settings")
    assert r_set.status_code == 200
    assert r_set.json()["provider"] == "mock"

    r_patch = client.patch("/api/settings", json={"confidence_threshold": 0.72})
    assert r_patch.status_code == 200
    assert r_patch.json()["confidence_threshold"] == 0.72
