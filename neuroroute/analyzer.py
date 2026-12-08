"""Intelligent query analyzer for dynamic execution graph construction."""

from __future__ import annotations

import re

from neuroroute.config import Settings
from neuroroute.schemas import (
    ComplexityLevel,
    ComputationalBudget,
    QueryAnalysis,
    RiskLevel,
)
from neuroroute.tools import SafeCalculator

_REASONING_CUES = (
    "why",
    "how does",
    "compare",
    "tradeoff",
    "trade-off",
    "analyze",
    "design",
    "architect",
    "explain",
    "evaluate",
    "step by step",
    "justify",
    "optimize",
)

_RETRIEVAL_CUES = (
    "neuroroute",
    "snh-ai-02",
    "spectov",
    "knowledge base",
    "according to",
    "citation",
    "policy",
    "guideline",
    "specification",
    "telemetry",
    "escalation",
    "safecalculator",
    "faiss",
    "baseline",
)

_HIGH_RISK_CUES = (
    "medical",
    "diagnosis",
    "legal",
    "compliance",
    "security",
    "production",
    "outage",
    "financial",
    "audit",
    "critical",
    "verify",
    "high-risk",
    "high risk",
)

_MULTIMODAL_CUES = ("image", "screenshot", "photo", "audio", "voice", "video", "diagram")

_MATH_WORD_CUES = ("calculate", "compute", "sum of", "multiply", "divide", "percentage", "cost of")


class QueryAnalyzer:
    """Classifies queries across complexity, reasoning, retrieval, tools, risk, and budget."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings

    def analyze(self, query: str, has_image: bool = False) -> QueryAnalysis:
        text = query.strip()
        lower = text.lower()
        words = re.findall(r"\w+", lower)
        word_count = len(words)

        extracted_expr = SafeCalculator.extract_expression(text)
        has_math_words = any(cue in lower for cue in _MATH_WORD_CUES)
        tool_required = extracted_expr is not None or (has_math_words and any(ch.isdigit() for ch in text))

        retrieval_hits = [cue for cue in _RETRIEVAL_CUES if cue in lower]
        retrieval_required = len(retrieval_hits) > 0

        reasoning_hits = [cue for cue in _REASONING_CUES if cue in lower]
        multi_clause = text.count("?") > 1 or text.count(";") > 0 or " and " in lower
        reasoning_required = len(reasoning_hits) > 0 or word_count >= 18 or (retrieval_required and tool_required)

        high_risk_hits = [cue for cue in _HIGH_RISK_CUES if cue in lower]
        multimodal_cues_in_text = any(cue in lower for cue in _MULTIMODAL_CUES)
        multimodal_required = bool(has_image)

        if high_risk_hits:
            risk_level = RiskLevel.HIGH
        elif reasoning_required and (retrieval_required or word_count >= 25):
            risk_level = RiskLevel.MEDIUM
        else:
            risk_level = RiskLevel.LOW

        # Complexity score combines length, reasoning cues, multi-component needs, and risk
        complexity_score = 0
        if word_count >= 12:
            complexity_score += 1
        if word_count >= 26:
            complexity_score += 1
        if reasoning_hits:
            complexity_score += 1
        if multi_clause:
            complexity_score += 1
        if retrieval_required and tool_required:
            complexity_score += 1
        if risk_level == RiskLevel.HIGH:
            complexity_score += 1
        if multimodal_required:
            complexity_score += 1

        if complexity_score >= 3:
            complexity = ComplexityLevel.COMPLEX
        elif complexity_score >= 1 or retrieval_required or tool_required:
            complexity = ComplexityLevel.MODERATE
        else:
            complexity = ComplexityLevel.SIMPLE

        budget = self._allocate_budget(complexity, risk_level)
        explanation = self._build_explanation(
            complexity=complexity,
            reasoning_required=reasoning_required,
            retrieval_required=retrieval_required,
            tool_required=tool_required,
            risk_level=risk_level,
            multimodal_required=multimodal_required,
            retrieval_hits=retrieval_hits,
            reasoning_hits=reasoning_hits,
            high_risk_hits=high_risk_hits,
            extracted_expr=extracted_expr,
        )

        return QueryAnalysis(
            complexity=complexity,
            reasoning_required=reasoning_required,
            retrieval_required=retrieval_required,
            tool_required=tool_required,
            multimodal_required=multimodal_required,
            risk_level=risk_level,
            budget=budget,
            explanation=explanation,
            signals={
                "word_count": word_count,
                "complexity_score": complexity_score,
                "reasoning_cues": reasoning_hits,
                "retrieval_cues": retrieval_hits,
                "high_risk_cues": high_risk_hits,
                "extracted_expression": extracted_expr,
                "has_image_attachment": bool(has_image),
                "multimodal_cues_in_text": multimodal_cues_in_text,
            },
        )

    def _allocate_budget(
        self,
        complexity: ComplexityLevel,
        risk_level: RiskLevel,
    ) -> ComputationalBudget:
        default_calls = self.settings.default_max_model_calls if self.settings else 4
        default_tokens = self.settings.default_token_budget if self.settings else 4096
        default_latency = self.settings.default_max_latency_ms if self.settings else 15000.0
        default_esc = self.settings.default_max_escalations if self.settings else 1

        if complexity == ComplexityLevel.SIMPLE and risk_level == RiskLevel.LOW:
            return ComputationalBudget(
                max_model_calls=min(2, default_calls),
                max_tokens=min(1024, default_tokens),
                max_latency_ms=min(5000.0, default_latency),
                max_escalations=default_esc,
            )
        if complexity == ComplexityLevel.MODERATE and risk_level != RiskLevel.HIGH:
            return ComputationalBudget(
                max_model_calls=min(3, default_calls),
                max_tokens=min(2560, default_tokens),
                max_latency_ms=min(10000.0, default_latency),
                max_escalations=default_esc,
            )
        return ComputationalBudget(
            max_model_calls=default_calls,
            max_tokens=default_tokens,
            max_latency_ms=default_latency,
            max_escalations=default_esc,
        )

    @staticmethod
    def _build_explanation(
        *,
        complexity: ComplexityLevel,
        reasoning_required: bool,
        retrieval_required: bool,
        tool_required: bool,
        risk_level: RiskLevel,
        multimodal_required: bool,
        retrieval_hits: list[str],
        reasoning_hits: list[str],
        high_risk_hits: list[str],
        extracted_expr: str | None,
    ) -> str:
        parts = [f"Classified as {complexity.value} complexity with {risk_level.value} risk."]
        if retrieval_required:
            parts.append(f"Retrieval enabled due to domain cues ({', '.join(retrieval_hits[:3])}).")
        if tool_required:
            detail = f"expression '{extracted_expr}'" if extracted_expr else "quantitative cues"
            parts.append(f"Calculator tool enabled for {detail}.")
        if reasoning_required:
            cues = ", ".join(reasoning_hits[:3]) if reasoning_hits else "multi-clause structure"
            parts.append(f"Reasoning required ({cues}).")
        if high_risk_hits:
            parts.append(f"Elevated risk cues detected ({', '.join(high_risk_hits[:3])}).")
        if multimodal_required:
            parts.append("Image attachment detected; routing to vision-capable inference node.")
        if not (retrieval_required or tool_required or reasoning_required):
            parts.append("Direct lightweight inference sufficient.")
        return " ".join(parts)
