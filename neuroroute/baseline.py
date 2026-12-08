"""Fixed-pipeline comparison baseline for NeuroRoute."""

from __future__ import annotations

from typing import Any, Callable

from neuroroute.graph import GraphExecutor
from neuroroute.schemas import (
    ComplexityLevel,
    ComputationalBudget,
    ExecutionGraph,
    ExecutionResult,
    GraphEdge,
    GraphNode,
    ModelTier,
    NodeType,
    QueryAnalysis,
    RiskLevel,
)


class FixedBaselinePipeline:
    """Executes a fixed, expensive pipeline (Retrieval -> Advanced -> Verify -> Confidence) on every query."""

    def __init__(self, executor: GraphExecutor) -> None:
        self.executor = executor

    @staticmethod
    def build_fixed_graph() -> ExecutionGraph:
        nodes = [
            GraphNode(
                node_id="b_retrieval",
                node_type=NodeType.RETRIEVAL,
                label="Baseline: Fixed Retrieval",
                config={"top_k": 3},
            ),
            GraphNode(
                node_id="b_advanced",
                node_type=NodeType.ADVANCED_MODEL,
                label="Baseline: Fixed Advanced Model",
                config={"tier": ModelTier.ADVANCED.value},
            ),
            GraphNode(
                node_id="b_verification",
                node_type=NodeType.VERIFICATION,
                label="Baseline: Fixed Verification",
                config={"tier": ModelTier.ADVANCED.value},
            ),
            GraphNode(
                node_id="b_confidence",
                node_type=NodeType.CONFIDENCE,
                label="Baseline: Confidence Check",
            ),
        ]
        edges = [
            GraphEdge(source="b_retrieval", target="b_advanced", condition="always"),
            GraphEdge(source="b_advanced", target="b_verification", condition="always"),
            GraphEdge(source="b_verification", target="b_confidence", condition="always"),
        ]
        return ExecutionGraph(
            entry_node="b_retrieval",
            nodes=nodes,
            edges=edges,
            routing_explanation="Fixed baseline pipeline: always runs Retrieval -> Advanced Model -> Verification -> Confidence.",
        )

    def run(
        self,
        query: str,
        on_event: Callable[[dict[str, Any]], None] | None = None,
    ) -> ExecutionResult:
        baseline_analysis = QueryAnalysis(
            complexity=ComplexityLevel.COMPLEX,
            reasoning_required=True,
            retrieval_required=True,
            tool_required=False,
            risk_level=RiskLevel.HIGH,
            budget=ComputationalBudget(
                max_model_calls=4,
                max_tokens=8192,
                max_latency_ms=30000.0,
                max_escalations=0,
            ),
            explanation="Fixed baseline treats every query uniformly with full retrieval, advanced inference, and verification.",
        )
        graph = self.build_fixed_graph()
        if on_event:
            on_event({"type": "graph_built", "analysis": baseline_analysis.model_dump(), "graph": graph.model_dump()})
        return self.executor.execute(
            query=query,
            analysis=baseline_analysis,
            graph=graph,
            mode="baseline",
            on_event=on_event,
        )
