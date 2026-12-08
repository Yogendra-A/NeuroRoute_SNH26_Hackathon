"""Tests for QueryAnalyzer classification and budget allocation."""

from neuroroute.analyzer import QueryAnalyzer
from neuroroute.schemas import ComplexityLevel, RiskLevel


def test_simple_query_classification():
    analyzer = QueryAnalyzer()
    res = analyzer.analyze("What is the capital of France?")
    assert res.complexity == ComplexityLevel.SIMPLE
    assert res.risk_level == RiskLevel.LOW
    assert res.retrieval_required is False
    assert res.tool_required is False
    assert res.budget.max_model_calls == 2
    assert "simple" in res.explanation.lower()


def test_retrieval_query_classification():
    analyzer = QueryAnalyzer()
    res = analyzer.analyze("According to the NeuroRoute specification, how does FAISS retrieval work?")
    assert res.retrieval_required is True
    assert res.tool_required is False
    assert res.complexity in (ComplexityLevel.MODERATE, ComplexityLevel.COMPLEX)
    assert "retrieval" in res.explanation.lower()


def test_tool_query_classification():
    analyzer = QueryAnalyzer()
    res = analyzer.analyze("Calculate (1250 * 0.18) + 45")
    assert res.tool_required is True
    assert res.signals["extracted_expression"] == "(1250 * 0.18) + 45"


def test_complex_high_risk_query_classification():
    analyzer = QueryAnalyzer()
    res = analyzer.analyze(
        "Analyze the security and compliance tradeoffs of NeuroRoute SafeCalculator "
        "in production and explain why arbitrary eval is prohibited."
    )
    assert res.complexity == ComplexityLevel.COMPLEX
    assert res.risk_level == RiskLevel.HIGH
    assert res.reasoning_required is True
    assert res.retrieval_required is True
    assert res.budget.max_model_calls == 4
