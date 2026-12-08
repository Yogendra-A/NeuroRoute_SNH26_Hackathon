"""Structured Pydantic schemas for NeuroRoute."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


class ComplexityLevel(str, Enum):
    SIMPLE = "simple"
    MODERATE = "moderate"
    COMPLEX = "complex"


class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class ModelTier(str, Enum):
    LIGHTWEIGHT = "lightweight"
    ADVANCED = "advanced"
    VISION = "vision"


class NodeType(str, Enum):
    LIGHTWEIGHT_MODEL = "lightweight_model"
    ADVANCED_MODEL = "advanced_model"
    VISION = "vision"
    RETRIEVAL = "retrieval"
    CALCULATOR = "calculator"
    SYNTHESIS = "synthesis"
    VERIFICATION = "verification"
    CONFIDENCE = "confidence"


class ExecutionStatus(str, Enum):
    SUCCESS = "success"
    FAILED = "failed"
    SKIPPED = "skipped"
    ESCALATED = "escalated"
    BUDGET_EXHAUSTED = "budget_exhausted"


class ComputationalBudget(BaseModel):
    """Execution limits enforced by the graph executor."""

    max_model_calls: int = Field(default=4, ge=1)
    max_tokens: int = Field(default=4096, ge=128)
    max_latency_ms: float = Field(default=15000.0, gt=0.0)
    max_escalations: int = Field(default=1, ge=0)


class QueryAnalysis(BaseModel):
    """Structured classification produced by the QueryAnalyzer."""

    complexity: ComplexityLevel
    reasoning_required: bool
    retrieval_required: bool
    tool_required: bool
    multimodal_required: bool = False
    risk_level: RiskLevel
    budget: ComputationalBudget
    explanation: str
    signals: dict[str, Any] = Field(default_factory=dict)


class RetrievalHit(BaseModel):
    """A single retrieved knowledge base document."""

    doc_id: str
    title: str
    content: str
    citation: str
    score: float = Field(ge=0.0, le=1.0)
    tags: list[str] = Field(default_factory=list)


class RetrievalResult(BaseModel):
    """Outcome of a knowledge base lookup."""

    query: str
    hits: list[RetrievalHit] = Field(default_factory=list)
    top_score: float = 0.0
    latency_ms: float = 0.0
    error: str | None = None


class ToolResult(BaseModel):
    """Outcome of a tool invocation."""

    tool_name: str
    expression: str
    success: bool
    output: str | None = None
    numeric_value: float | None = None
    latency_ms: float = 0.0
    error: str | None = None


class ModelRequest(BaseModel):
    """Provider-independent model invocation request."""

    prompt: str
    system_prompt: str = "You are a concise, accurate AI assistant."
    tier: ModelTier = ModelTier.LIGHTWEIGHT
    max_tokens: int = Field(default=512, ge=16)
    temperature: float = Field(default=0.2, ge=0.0, le=1.0)
    image_bytes: bytes | None = Field(default=None, exclude=True)
    image_mime_type: str | None = None


class ModelResponse(BaseModel):
    """Provider-independent model invocation response."""

    text: str = ""
    model_id: str
    provider: str
    tier: ModelTier
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: float = 0.0
    estimated_cost_usd: float = 0.0
    success: bool = True
    error: str | None = None


class VerificationResult(BaseModel):
    """Result from the verification node."""

    status: str = Field(description="verified | uncertain | contradicted | skipped")
    issues: list[str] = Field(default_factory=list)
    explanation: str = ""
    model_used: str | None = None


class ConfidenceSignal(BaseModel):
    """Individual measurable signal contributing to heuristic confidence."""

    name: str
    value: float = Field(ge=0.0, le=1.0)
    weight: float = Field(ge=0.0, le=1.0)
    detail: str


class ConfidenceEstimate(BaseModel):
    """Heuristic quality estimate (explicitly NOT a calibrated probability)."""

    score: float = Field(ge=0.0, le=1.0)
    is_calibrated: bool = Field(
        default=False,
        description="Always False: heuristic quality score, not a calibrated probability.",
    )
    should_escalate: bool = False
    reason: str
    signals: list[ConfidenceSignal] = Field(default_factory=list)


class GraphNode(BaseModel):
    """A node in the runtime execution graph."""

    node_id: str
    node_type: NodeType
    label: str
    config: dict[str, Any] = Field(default_factory=dict)


class GraphEdge(BaseModel):
    """A directed edge (optionally conditional) in the execution graph."""

    source: str
    target: str
    condition: str = "always"


class ExecutionGraph(BaseModel):
    """Query-specific execution graph constructed at runtime."""

    graph_id: str = Field(default_factory=lambda: f"graph-{uuid4().hex[:8]}")
    entry_node: str
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    routing_explanation: str


class NodeTrace(BaseModel):
    """Execution record for a single node invocation."""

    node_id: str
    node_type: NodeType
    status: ExecutionStatus
    started_at: str = Field(default_factory=utc_now_iso)
    duration_ms: float = 0.0
    input_summary: str = ""
    output_summary: str = ""
    error: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class EscalationEvent(BaseModel):
    """Record of an automatic escalation triggered during execution."""

    from_node: str
    to_node: str
    reason: str
    before_confidence: float
    after_confidence: float | None = None


class ExecutionResult(BaseModel):
    """Complete record of an adaptive or baseline pipeline execution."""

    run_id: str = Field(default_factory=lambda: f"run-{uuid4().hex[:12]}")
    created_at: str = Field(default_factory=utc_now_iso)
    query: str
    mode: str = Field(description="adaptive | baseline")
    provider: str = Field(default="mock", description="mock | groq | gemini")
    data_mode: str = Field(default="simulated", description="live | simulated")
    modality: str = Field(default="text", description="text | image")
    image_metadata: dict[str, Any] | None = None
    analysis: QueryAnalysis | None = None
    graph: ExecutionGraph
    node_traces: list[NodeTrace] = Field(default_factory=list)
    escalations: list[EscalationEvent] = Field(default_factory=list)
    final_answer: str = ""
    confidence: ConfidenceEstimate | None = None
    verification: VerificationResult | None = None
    citations: list[str] = Field(default_factory=list)
    total_latency_ms: float = 0.0
    model_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_cost_usd: float = 0.0
    executed_nodes: list[str] = Field(default_factory=list)
    skipped_nodes: list[str] = Field(default_factory=list)
    failures: list[str] = Field(default_factory=list)
    status: ExecutionStatus = ExecutionStatus.SUCCESS
