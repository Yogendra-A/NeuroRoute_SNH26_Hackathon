"""Phase 3 regression tests: multimodal vision, security, fallback, and escalation safety."""

from __future__ import annotations

import base64
from pathlib import Path

from fastapi.testclient import TestClient

from neuroroute.api import create_app
from neuroroute.config import Settings
from neuroroute.engine import NeuroRouteEngine
from neuroroute.providers import BudgetTracker, ModelManager, ModelProvider
from neuroroute.schemas import (
    ComputationalBudget,
    ExecutionStatus,
    ModelRequest,
    ModelResponse,
    ModelTier,
    NodeType,
)
from neuroroute.telemetry import TelemetryStore


class _FailingTierProvider(ModelProvider):
    name = "mock"

    def __init__(self, fail_tier: ModelTier) -> None:
        self.fail_tier = fail_tier
        self.calls: list[ModelTier] = []

    def generate(self, request: ModelRequest, model_id: str) -> ModelResponse:
        self.calls.append(request.tier)
        if request.tier == self.fail_tier:
            return ModelResponse(
                text="",
                model_id=model_id,
                provider=self.name,
                tier=request.tier,
                success=False,
                error=f"Simulated failure for {request.tier.value}",
            )
        return ModelResponse(
            text="Short",
            model_id=model_id,
            provider=self.name,
            tier=request.tier,
            input_tokens=10,
            output_tokens=2,
            success=True,
        )


def test_multimodal_image_routing_and_validation(tmp_path: Path):
    settings = Settings(
        provider="mock",
        db_path=str(tmp_path / "t.db"),
        kb_path="data/knowledge_base.json",
    )
    engine = NeuroRouteEngine(settings=settings)
    png_bytes = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFBQIAX8jx0gAAAABJRU5ErkJggg=="
    )

    res = engine.run(
        "What color is this image?",
        image_bytes=png_bytes,
        image_mime_type="image/png",
        image_filename="red.png",
    )
    assert res.status == ExecutionStatus.SUCCESS
    assert res.modality == "image"
    assert res.image_metadata is not None
    assert res.image_metadata["filename"] == "red.png"
    assert "n_vision" in res.executed_nodes
    assert any(n.node_type == NodeType.VISION for n in res.graph.nodes)


def test_api_rejects_invalid_image_payloads_and_never_leaks_keys(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_super_secret_test_key_12345")
    monkeypatch.setenv("GEMINI_API_KEY", "AIza_super_secret_gemini_key_67890")
    settings = Settings(
        provider="mock",
        db_path=str(tmp_path / "t.db"),
        kb_path="data/knowledge_base.json",
    )
    app = create_app(settings=settings)
    client = TestClient(app)

    # Settings must never expose raw API keys
    r_set = client.get("/api/settings")
    assert r_set.status_code == 200
    body_text = r_set.text
    assert "gsk_super_secret_test_key_12345" not in body_text
    assert "AIza_super_secret_gemini_key_67890" not in body_text

    # Invalid base64 must return 400
    r_bad_b64 = client.post(
        "/api/infer",
        json={
            "query": "Describe image",
            "mode": "adaptive",
            "image_base64": "not-valid-base64!!!",
            "image_mime_type": "image/png",
        },
    )
    assert r_bad_b64.status_code == 400

    # Baseline mode must reject image attachment
    r_base_img = client.post(
        "/api/infer",
        json={
            "query": "Describe image",
            "mode": "baseline",
            "image_base64": "iVBORw0KGgo=",
            "image_mime_type": "image/png",
        },
    )
    assert r_base_img.status_code == 400


def test_escalation_skips_verify_when_escalated_advanced_model_fails(tmp_path: Path):
    provider = _FailingTierProvider(fail_tier=ModelTier.ADVANCED)
    settings = Settings(
        provider="mock",
        db_path=str(tmp_path / "t.db"),
        kb_path="data/knowledge_base.json",
        confidence_threshold=0.95,
    )
    engine = NeuroRouteEngine(
        settings=settings,
        provider=provider,
        telemetry=TelemetryStore(tmp_path / "t.db"),
    )
    res = engine.run("What is the capital of France?")
    assert "n_escalate_advanced" in res.executed_nodes
    assert "n_escalate_verify" not in res.executed_nodes
    assert "n_escalate_verify" in res.skipped_nodes


def test_model_manager_sanitizes_provider_errors(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_secret_leak_check_999")
    settings = Settings(provider="groq")
    mgr = ModelManager(settings)
    sanitized = mgr._sanitize_error("Auth error with token gsk_secret_leak_check_999")
    assert sanitized is not None
    assert "gsk_secret_leak_check_999" not in sanitized
    assert "[REDACTED]" in sanitized


def test_budget_tracker_cannot_be_bypassed():
    settings = Settings(provider="mock")
    mgr = ModelManager(settings)
    tracker = BudgetTracker(ComputationalBudget(max_model_calls=1, max_tokens=4096))

    r1 = mgr.invoke(ModelRequest(prompt="Hi", tier=ModelTier.LIGHTWEIGHT), budget_tracker=tracker)
    assert r1.success is True
    r2 = mgr.invoke(ModelRequest(prompt="Hi again", tier=ModelTier.ADVANCED), budget_tracker=tracker)
    assert r2.success is False
    assert "budget exhausted" in (r2.error or "").lower()


def test_saved_benchmarks_vision_sample_and_run_data_mode_labels(tmp_path: Path):
    settings = Settings(
        provider="mock",
        db_path=str(tmp_path / "t.db"),
        kb_path="data/knowledge_base.json",
    )
    app = create_app(settings=settings)
    client = TestClient(app)

    # Saved benchmarks list & load
    r_list = client.get("/api/benchmark/saved")
    assert r_list.status_code == 200
    assert r_list.json()["canonical"] == "live_groq_25.json"

    r_load = client.get("/api/benchmark/saved/live_groq_25.json")
    assert r_load.status_code == 200
    assert r_load.json()["data_mode"] == "live"

    # Path traversal blocked
    r_bad = client.get("/api/benchmark/saved/..%2F..%2F.env")
    assert r_bad.status_code in (400, 404)

    # Demo vision sample PNG
    r_img = client.get("/api/demo/vision-sample")
    assert r_img.status_code == 200
    assert r_img.headers["content-type"].startswith("image/png")

    # Individual run data_mode & provider label in /api/runs
    r_infer = client.post("/api/infer", json={"query": "Hello!", "mode": "adaptive"})
    assert r_infer.status_code == 200
    assert r_infer.json()["data_mode"] == "simulated"
    assert r_infer.json()["provider"] == "mock"

    r_runs = client.get("/api/runs")
    assert r_runs.status_code == 200
    assert r_runs.json()["runs"][0]["data_mode"] == "simulated"
    assert r_runs.json()["runs"][0]["provider"] == "mock"
