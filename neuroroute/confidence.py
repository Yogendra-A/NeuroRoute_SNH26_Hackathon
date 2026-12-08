"""Heuristic confidence estimation from measurable execution signals."""

from __future__ import annotations

from neuroroute.schemas import (
    ConfidenceEstimate,
    ConfidenceSignal,
    QueryAnalysis,
    RetrievalResult,
    RiskLevel,
    ToolResult,
    VerificationResult,
)

_UNCERTAINTY_PHRASES = (
    "insufficient",
    "unable to verify",
    "cannot determine",
    "not enough information",
    "failed to",
)


class ConfidenceEstimator:
    """Computes a heuristic quality score (never presented as a calibrated probability)."""

    def __init__(self, threshold: float = 0.65) -> None:
        self.threshold = threshold

    def estimate(
        self,
        *,
        analysis: QueryAnalysis,
        answer_text: str,
        model_succeeded: bool,
        retrieval_result: RetrievalResult | None = None,
        tool_result: ToolResult | None = None,
        verification_result: VerificationResult | None = None,
    ) -> ConfidenceEstimate:
        signals: list[ConfidenceSignal] = []

        # 1. Response completeness
        lowered = answer_text.lower().strip()
        has_uncertainty = any(phrase in lowered for phrase in _UNCERTAINTY_PHRASES)
        if not model_succeeded or not lowered:
            comp_val = 0.05
            comp_detail = "Model output missing or provider call failed."
        elif has_uncertainty:
            comp_val = 0.45
            comp_detail = "Response contains uncertainty or insufficiency markers."
        elif len(lowered) < 12:
            comp_val = 0.65
            comp_detail = "Response is very short."
        else:
            comp_val = 0.95
            comp_detail = "Model produced a complete non-empty response."
        signals.append(
            ConfidenceSignal(name="response_completeness", value=comp_val, weight=0.25, detail=comp_detail)
        )

        # 2. Retrieval relevance
        if analysis.retrieval_required:
            if retrieval_result is None or retrieval_result.error or not retrieval_result.hits:
                ret_val = 0.15
                ret_detail = "Retrieval required but returned no relevant hits."
            else:
                ret_val = round(min(1.0, max(0.2, retrieval_result.top_score * 1.45)), 4)
                ret_detail = f"Top FAISS similarity score={retrieval_result.top_score:.3f} ({len(retrieval_result.hits)} hits)."
        else:
            ret_val = 0.85
            ret_detail = "Retrieval not required for this query."
        signals.append(
            ConfidenceSignal(name="retrieval_relevance", value=ret_val, weight=0.25, detail=ret_detail)
        )

        # 3. Tool execution status
        if analysis.tool_required:
            if tool_result is not None and tool_result.success:
                tool_val = 1.0
                tool_detail = f"Calculator succeeded ({tool_result.expression} = {tool_result.output})."
            else:
                tool_val = 0.15
                err = tool_result.error if tool_result else "not executed"
                tool_detail = f"Calculator required but failed ({err})."
        else:
            tool_val = 0.85
            tool_detail = "External tool not required."
        signals.append(
            ConfidenceSignal(name="tool_execution_status", value=tool_val, weight=0.20, detail=tool_detail)
        )

        # 4. Verification status
        if verification_result is None or verification_result.status == "skipped":
            ver_val = 0.78 if analysis.risk_level == RiskLevel.LOW else 0.50
            ver_detail = "Verification skipped."
        elif verification_result.status == "verified":
            ver_val = 1.0
            ver_detail = "Verification passed."
        elif verification_result.status == "uncertain":
            ver_val = 0.40
            ver_detail = "Verification flagged uncertainty."
        else:
            ver_val = 0.10
            ver_detail = f"Verification status: {verification_result.status}."
        signals.append(
            ConfidenceSignal(name="verification_status", value=ver_val, weight=0.20, detail=ver_detail)
        )

        # 5. Evidence availability
        needs_evidence = analysis.retrieval_required or analysis.tool_required
        has_citations = bool(retrieval_result and retrieval_result.hits)
        has_tool_out = bool(tool_result and tool_result.success)
        if not needs_evidence:
            ev_val = 0.85
            ev_detail = "No external evidence required."
        elif (not analysis.retrieval_required or has_citations) and (not analysis.tool_required or has_tool_out):
            ev_val = 1.0
            ev_detail = "All required evidence sources produced output."
        else:
            ev_val = 0.25
            ev_detail = "One or more required evidence sources missing."
        signals.append(
            ConfidenceSignal(name="evidence_availability", value=ev_val, weight=0.10, detail=ev_detail)
        )

        score = round(sum(s.value * s.weight for s in signals), 4)
        should_escalate = score < self.threshold or not model_succeeded

        reason = (
            f"Heuristic quality score {score:.3f} < threshold {self.threshold:.2f}; escalation recommended."
            if should_escalate
            else f"Heuristic quality score {score:.3f} >= threshold {self.threshold:.2f}; quality acceptable."
        )

        return ConfidenceEstimate(
            score=score,
            is_calibrated=False,
            should_escalate=should_escalate,
            reason=reason,
            signals=signals,
        )
