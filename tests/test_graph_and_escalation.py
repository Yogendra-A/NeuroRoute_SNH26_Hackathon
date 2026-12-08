"""Tests for dynamic graph construction, conditional execution, escalation, and budgets."""

from pathlib import Path

from neuroroute.config import Settings
from neuroroute.engine import NeuroRouteEngine
from neuroroute.providers import MockModelProvider
from neuroroute.schemas import (
    ComplexityLevel,
    ComputationalBudget,
    ExecutionStatus,
    ModelRequest,
    ModelTier,
    NodeType,
    QueryAnalysis,
    RiskLevel,
)
from neuroroute.telemetry import TelemetryStore


def _make_engine(tmp_path: Path, provider=None, **settings_kwargs) -> NeuroRouteEngine:
    kb_path = Path(__file__).resolve().parent.parent / "data" / "knowledge_base.json"
    db_path = tmp_path / "test_telemetry.db"
    settings = Settings(
        provider="mock",
        kb_path=str(kb_path),
        db_path=str(db_path),
        **settings_kwargs,
    )
    return NeuroRouteEngine(settings=settings, provider=provider, telemetry=TelemetryStore(db_path))


def test_distinct_dynamic_graphs_constructed(tmp_path: Path):
    engine = _make_engine(tmp_path)

    g_simple = engine.run("What is the capital of France?")
    g_math = engine.run("Calculate (100 * 2) + 50")
    g_ret = engine.run("What is the NeuroRoute specification for FAISS?")
    g_complex = engine.run(
        "Analyze the security and compliance tradeoffs of NeuroRoute SafeCalculator "
        "in production and explain why arbitrary eval is prohibited."
    )

    assert g_simple.executed_nodes == ["n_lightweight", "n_confidence"]
    assert g_math.executed_nodes == ["n_calculator", "n_lightweight", "n_confidence"]
    assert g_ret.executed_nodes == ["n_retrieval", "n_lightweight", "n_confidence"]
    assert g_complex.executed_nodes == ["n_retrieval", "n_synthesis", "n_verification", "n_confidence"]

    # Escalation nodes were constructed conditionally and skipped when confidence was sufficient
    assert "n_escalate_advanced" in g_simple.skipped_nodes


def test_automatic_escalation_on_low_confidence(tmp_path: Path):
    def responder(req: ModelRequest, model_id: str) -> str:
        if req.tier == ModelTier.LIGHTWEIGHT:
            return "Insufficient information; unable to verify."
        if "verify the candidate answer" in req.prompt.lower():
            return "STATUS: VERIFIED\nISSUES: None\nEXPLANATION: Verified by advanced model."
        return "Verified advanced answer: Paris is the capital of France."

    provider = MockModelProvider(custom_responder=responder)
    engine = _make_engine(tmp_path, provider=provider, confidence_threshold=0.75)

    res = engine.run("What is the capital of France?")
    assert res.status == ExecutionStatus.ESCALATED
    assert len(res.escalations) == 1
    assert res.escalations[0].from_node == "n_confidence"
    assert res.escalations[0].to_node == "n_escalate_advanced"
    assert "n_escalate_advanced" in res.executed_nodes
    assert "n_confidence_post" in res.executed_nodes
    assert res.confidence is not None
    assert res.confidence.is_calibrated is False


def test_budget_enforcement_stops_escalation(tmp_path: Path):
    def responder(req: ModelRequest, model_id: str) -> str:
        return "Insufficient data."

    provider = MockModelProvider(custom_responder=responder)
    engine = _make_engine(tmp_path, provider=provider, confidence_threshold=0.90)

    analysis = QueryAnalysis(
        complexity=ComplexityLevel.SIMPLE,
        reasoning_required=False,
        retrieval_required=False,
        tool_required=False,
        risk_level=RiskLevel.LOW,
        budget=ComputationalBudget(max_model_calls=1, max_tokens=2048, max_escalations=1),
        explanation="Tight 1-call budget test.",
    )
    graph = engine.graph_builder.build(analysis)
    res = engine.executor.execute("Hello", analysis, graph)

    # Initial lightweight call uses the 1 allowed model call; escalation is blocked by budget
    assert res.model_calls == 1
    assert len(res.escalations) == 0
    assert any("Escalation blocked" in f for f in res.failures)
    assert "n_escalate_advanced" in res.skipped_nodes
