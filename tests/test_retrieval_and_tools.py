"""Tests for FAISS retrieval and SafeCalculator tool safety."""

from pathlib import Path

from neuroroute.retrieval import KnowledgeBase
from neuroroute.tools import SafeCalculator


def test_retrieval_returns_relevant_hits_with_citations():
    kb_path = Path(__file__).resolve().parent.parent / "data" / "knowledge_base.json"
    kb = KnowledgeBase(kb_path)
    res = kb.search("How does NeuroRoute use FAISS IndexFlatIP for selective retrieval?", top_k=2)
    assert res.error is None
    assert len(res.hits) >= 1
    assert res.top_score > 0.12
    assert res.hits[0].citation
    assert any(h.doc_id == "KB-004" for h in res.hits)


def test_retrieval_handles_missing_file_gracefully(tmp_path: Path):
    kb = KnowledgeBase(tmp_path / "does_not_exist.json")
    res = kb.search("anything")
    assert res.error is not None
    assert res.hits == []
    assert res.top_score == 0.0


def test_calculator_evaluates_valid_expressions():
    calc = SafeCalculator()
    assert calc.evaluate("(1250 * 0.18) + 45").numeric_value == 270.0
    assert calc.evaluate("sqrt(144) + 25 * 4").numeric_value == 112.0
    assert calc.evaluate("round(pi, 2)").numeric_value == 3.14


def test_calculator_blocks_arbitrary_code_execution():
    calc = SafeCalculator()
    dangerous_inputs = [
        "__import__('os').system('echo pwned')",
        "open('secret.txt').read()",
        "eval('1+1')",
        "lambda x: x + 1",
        "[x for x in range(10)]",
        "2 ** 50000",
        "1 / 0",
    ]
    for expr in dangerous_inputs:
        res = calc.evaluate(expr)
        assert res.success is False
        assert res.error
