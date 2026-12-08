"""Dynamic execution graph builder and runtime executor."""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable

from neuroroute.confidence import ConfidenceEstimator
from neuroroute.providers import BudgetTracker, ModelManager
from neuroroute.retrieval import KnowledgeBase
from neuroroute.schemas import (
    ComplexityLevel,
    EscalationEvent,
    ExecutionGraph,
    ExecutionResult,
    ExecutionStatus,
    GraphEdge,
    GraphNode,
    ModelRequest,
    ModelTier,
    NodeTrace,
    NodeType,
    QueryAnalysis,
    RetrievalResult,
    RiskLevel,
    ToolResult,
    VerificationResult,
)
from neuroroute.tools import SafeCalculator


class DynamicGraphBuilder:
    """Constructs a query-specific execution graph at runtime from QueryAnalysis."""

    def build(self, analysis: QueryAnalysis) -> ExecutionGraph:
        nodes: list[GraphNode] = []
        edges: list[GraphEdge] = []
        reasons: list[str] = []

        # 1. Optional independent evidence-gathering nodes (parallelizable)
        evidence_nodes: list[str] = []
        if analysis.retrieval_required:
            nodes.append(
                GraphNode(
                    node_id="n_retrieval",
                    node_type=NodeType.RETRIEVAL,
                    label="FAISS Knowledge Retrieval",
                    config={"top_k": 3, "parallel_group": "evidence"},
                )
            )
            evidence_nodes.append("n_retrieval")
            reasons.append("retrieval")

        if analysis.tool_required:
            nodes.append(
                GraphNode(
                    node_id="n_calculator",
                    node_type=NodeType.CALCULATOR,
                    label="Safe AST Calculator",
                    config={"parallel_group": "evidence"},
                )
            )
            evidence_nodes.append("n_calculator")
            reasons.append("calculator")

        # 2. Primary inference / synthesis / vision node
        use_advanced_primary = (
            analysis.complexity == ComplexityLevel.COMPLEX and analysis.risk_level == RiskLevel.HIGH
        )
        use_synthesis = (len(evidence_nodes) >= 2) or (
            len(evidence_nodes) == 1 and analysis.reasoning_required
        )

        if analysis.multimodal_required:
            primary_id = "n_vision"
            nodes.append(
                GraphNode(
                    node_id=primary_id,
                    node_type=NodeType.VISION,
                    label="Vision Model Inference",
                    config={"tier": ModelTier.VISION.value},
                )
            )
            reasons.append("vision_model")
        elif use_synthesis:
            primary_tier = ModelTier.ADVANCED if use_advanced_primary else ModelTier.LIGHTWEIGHT
            primary_id = "n_synthesis"
            nodes.append(
                GraphNode(
                    node_id=primary_id,
                    node_type=NodeType.SYNTHESIS,
                    label=f"Response Synthesis ({primary_tier.value})",
                    config={"tier": primary_tier.value},
                )
            )
            reasons.append(f"synthesis({primary_tier.value})")
        elif use_advanced_primary:
            primary_id = "n_advanced"
            nodes.append(
                GraphNode(
                    node_id=primary_id,
                    node_type=NodeType.ADVANCED_MODEL,
                    label="Advanced Model Inference",
                    config={"tier": ModelTier.ADVANCED.value},
                )
            )
            reasons.append("advanced_model")
        else:
            primary_id = "n_lightweight"
            nodes.append(
                GraphNode(
                    node_id=primary_id,
                    node_type=NodeType.LIGHTWEIGHT_MODEL,
                    label="Lightweight Model Inference",
                    config={"tier": ModelTier.LIGHTWEIGHT.value},
                )
            )
            reasons.append("lightweight_model")

        for ev_id in evidence_nodes:
            edges.append(GraphEdge(source=ev_id, target=primary_id, condition="always"))

        # 3. Optional verification node
        last_main = primary_id
        needs_verification = (
            analysis.risk_level in (RiskLevel.MEDIUM, RiskLevel.HIGH)
            or analysis.complexity == ComplexityLevel.COMPLEX
        )
        if needs_verification:
            nodes.append(
                GraphNode(
                    node_id="n_verification",
                    node_type=NodeType.VERIFICATION,
                    label="Response Verification",
                    config={"tier": ModelTier.LIGHTWEIGHT.value},
                )
            )
            edges.append(GraphEdge(source=last_main, target="n_verification", condition="always"))
            last_main = "n_verification"
            reasons.append("verification")

        # 4. Confidence estimation node
        nodes.append(
            GraphNode(
                node_id="n_confidence",
                node_type=NodeType.CONFIDENCE,
                label="Heuristic Confidence Check",
            )
        )
        edges.append(GraphEdge(source=last_main, target="n_confidence", condition="always"))
        reasons.append("confidence")

        # 5. Conditional escalation branch (if primary was not already advanced or vision)
        if not use_advanced_primary and not analysis.multimodal_required:
            nodes.append(
                GraphNode(
                    node_id="n_escalate_advanced",
                    node_type=NodeType.ADVANCED_MODEL,
                    label="Escalation: Advanced Model",
                    config={"tier": ModelTier.ADVANCED.value, "is_escalation": True},
                )
            )
            nodes.append(
                GraphNode(
                    node_id="n_escalate_verify",
                    node_type=NodeType.VERIFICATION,
                    label="Escalation: Verification",
                    config={"tier": ModelTier.ADVANCED.value, "is_escalation": True},
                )
            )
            nodes.append(
                GraphNode(
                    node_id="n_confidence_post",
                    node_type=NodeType.CONFIDENCE,
                    label="Post-Escalation Confidence",
                    config={"is_post_escalation": True},
                )
            )
            edges.append(
                GraphEdge(
                    source="n_confidence",
                    target="n_escalate_advanced",
                    condition="if_escalate",
                )
            )
            edges.append(
                GraphEdge(
                    source="n_escalate_advanced",
                    target="n_escalate_verify",
                    condition="always",
                )
            )
            edges.append(
                GraphEdge(
                    source="n_escalate_verify",
                    target="n_confidence_post",
                    condition="always",
                )
            )

        entry_node = evidence_nodes[0] if evidence_nodes else primary_id
        if len(evidence_nodes) > 1:
            pathway_desc = f"[{' || '.join(evidence_nodes)}] -> " + " -> ".join(
                r for r in reasons if r not in ("retrieval", "calculator")
            )
        else:
            pathway_desc = " -> ".join(reasons)
        routing_explanation = (
            f"Constructed graph with pathway: {pathway_desc}. "
            f"Basis: {analysis.explanation}"
        )

        return ExecutionGraph(
            entry_node=entry_node,
            nodes=nodes,
            edges=edges,
            routing_explanation=routing_explanation,
        )


class GraphExecutor:
    """Executes an ExecutionGraph with bounded escalation, budget limits, and tracing."""

    def __init__(
        self,
        model_manager: ModelManager,
        knowledge_base: KnowledgeBase,
        calculator: SafeCalculator,
        confidence_estimator: ConfidenceEstimator,
    ) -> None:
        self.model_manager = model_manager
        self.knowledge_base = knowledge_base
        self.calculator = calculator
        self.confidence_estimator = confidence_estimator

    def execute(
        self,
        query: str,
        analysis: QueryAnalysis,
        graph: ExecutionGraph,
        mode: str = "adaptive",
        on_event: Callable[[dict[str, Any]], None] | None = None,
        image_bytes: bytes | None = None,
        image_mime_type: str | None = None,
        image_metadata: dict[str, Any] | None = None,
    ) -> ExecutionResult:
        run_start = time.perf_counter()
        budget_tracker = BudgetTracker(analysis.budget)

        node_map = {n.node_id: n for n in graph.nodes}
        outgoing: dict[str, list[GraphEdge]] = {}
        incoming: dict[str, list[GraphEdge]] = {n.node_id: [] for n in graph.nodes}
        for edge in graph.edges:
            outgoing.setdefault(edge.source, []).append(edge)
            if edge.target in incoming:
                incoming[edge.target].append(edge)

        state: dict[str, Any] = {
            "query": query,
            "analysis": analysis,
            "image_bytes": image_bytes,
            "image_mime_type": image_mime_type,
            "image_metadata": image_metadata,
            "lock": threading.Lock(),
            "retrieval_result": None,
            "tool_result": None,
            "answer_text": "",
            "model_succeeded": False,
            "verification_result": None,
            "confidence": None,
            "total_cost_usd": 0.0,
            "failures": [],
            "escalations": [],
        }

        traces: list[NodeTrace] = []
        executed_ids: list[str] = []

        # Bounded parallel execution for independent root evidence nodes (e.g. retrieval || calculator)
        parallel_roots = [
            n
            for n in graph.nodes
            if not incoming.get(n.node_id) and n.config.get("parallel_group") == "evidence"
        ]

        current_id: str | None = graph.entry_node
        if len(parallel_roots) > 1:
            if on_event:
                for n in parallel_roots:
                    on_event({"type": "node_started", "node_id": n.node_id, "node_type": n.node_type.value, "parallel": True})

            with ThreadPoolExecutor(max_workers=min(2, len(parallel_roots))) as pool:
                futures = [pool.submit(self._run_node, n, state, budget_tracker) for n in parallel_roots]
                for n, fut in zip(parallel_roots, futures):
                    trace = fut.result()
                    traces.append(trace)
                    executed_ids.append(n.node_id)
                    if on_event:
                        on_event({"type": "node_completed", "trace": trace.model_dump()})

            # Advance to the shared downstream target of the parallel evidence nodes
            first_out = outgoing.get(parallel_roots[0].node_id, [])
            current_id = first_out[0].target if first_out else None

        visited_guard = 0
        max_steps = len(graph.nodes) + 2

        while current_id is not None and visited_guard < max_steps:
            visited_guard += 1
            node = node_map[current_id]
            if on_event:
                on_event({"type": "node_started", "node_id": node.node_id, "node_type": node.node_type.value, "parallel": False})
            trace = self._run_node(node, state, budget_tracker)
            traces.append(trace)
            executed_ids.append(node.node_id)
            if on_event:
                on_event({"type": "node_completed", "trace": trace.model_dump()})

            # If an escalation model node itself failed, do not run downstream escalation verification on stale output
            if node.config.get("is_escalation") and node.node_type == NodeType.ADVANCED_MODEL and trace.status == ExecutionStatus.FAILED:
                current_id = None
                continue

            # Determine next node along outgoing edges
            next_id: str | None = None
            for edge in outgoing.get(node.node_id, []):
                if edge.condition == "always":
                    next_id = edge.target
                    break
                if edge.condition == "if_escalate":
                    conf = state["confidence"]
                    if conf is not None and conf.should_escalate:
                        can_esc, esc_reason = budget_tracker.can_escalate()
                        if can_esc:
                            budget_tracker.record_escalation()
                            esc_event = EscalationEvent(
                                from_node=node.node_id,
                                to_node=edge.target,
                                reason=conf.reason,
                                before_confidence=conf.score,
                            )
                            state["escalations"].append(esc_event)
                            if on_event:
                                on_event({"type": "escalation", "event": esc_event.model_dump()})
                            next_id = edge.target
                            break
                        else:
                            state["failures"].append(f"Escalation blocked: {esc_reason}")

            # Update post-escalation confidence if we just ran post-escalation confidence node
            if node.config.get("is_post_escalation") and state["escalations"] and state["confidence"]:
                state["escalations"][-1].after_confidence = state["confidence"].score

            current_id = next_id

        skipped_ids = [n.node_id for n in graph.nodes if n.node_id not in executed_ids]
        total_latency = round((time.perf_counter() - run_start) * 1000.0, 3)

        retrieval_res: RetrievalResult | None = state["retrieval_result"]
        citations = [h.citation for h in retrieval_res.hits] if retrieval_res else []

        final_answer = state["answer_text"]
        if not final_answer and state["failures"]:
            final_answer = (
                "Unable to complete model inference due to component failure(s): "
                + "; ".join(state["failures"])
            )

        status = ExecutionStatus.SUCCESS
        if not state["model_succeeded"]:
            status = ExecutionStatus.FAILED
        elif state["escalations"]:
            status = ExecutionStatus.ESCALATED

        active_provider = self.model_manager.provider.name
        return ExecutionResult(
            query=query,
            mode=mode,
            provider=active_provider,
            data_mode="simulated" if active_provider == "mock" else "live",
            modality="image" if image_bytes is not None else "text",
            image_metadata=image_metadata,
            analysis=analysis,
            graph=graph,
            node_traces=traces,
            escalations=state["escalations"],
            final_answer=final_answer,
            confidence=state["confidence"],
            verification=state["verification_result"],
            citations=citations,
            total_latency_ms=total_latency,
            model_calls=budget_tracker.model_calls,
            input_tokens=budget_tracker.input_tokens,
            output_tokens=budget_tracker.output_tokens,
            estimated_cost_usd=round(state["total_cost_usd"], 8),
            executed_nodes=executed_ids,
            skipped_nodes=skipped_ids,
            failures=state["failures"],
            status=status,
        )

    def _run_node(
        self,
        node: GraphNode,
        state: dict[str, Any],
        budget_tracker: BudgetTracker,
    ) -> NodeTrace:
        start = time.perf_counter()
        query: str = state["query"]
        analysis: QueryAnalysis = state["analysis"]

        try:
            if node.node_type == NodeType.RETRIEVAL:
                top_k = int(node.config.get("top_k", 3))
                res = self.knowledge_base.search(query, top_k=top_k)
                with state["lock"]:
                    state["retrieval_result"] = res
                    if res.error:
                        state["failures"].append(f"Retrieval warning: {res.error}")
                if res.error:
                    return NodeTrace(
                        node_id=node.node_id,
                        node_type=node.node_type,
                        status=ExecutionStatus.FAILED,
                        duration_ms=round((time.perf_counter() - start) * 1000.0, 3),
                        input_summary=query[:80],
                        error=res.error,
                    )
                return NodeTrace(
                    node_id=node.node_id,
                    node_type=node.node_type,
                    status=ExecutionStatus.SUCCESS,
                    duration_ms=round((time.perf_counter() - start) * 1000.0, 3),
                    input_summary=query[:80],
                    output_summary=f"Retrieved {len(res.hits)} doc(s), top_score={res.top_score:.3f}",
                    metadata={"doc_ids": [h.doc_id for h in res.hits], "top_score": res.top_score},
                )

            if node.node_type == NodeType.CALCULATOR:
                expr = SafeCalculator.extract_expression(query) or query
                tool_res: ToolResult = self.calculator.evaluate(expr)
                with state["lock"]:
                    state["tool_result"] = tool_res
                    if not tool_res.success:
                        state["failures"].append(f"Calculator error: {tool_res.error}")
                if not tool_res.success:
                    return NodeTrace(
                        node_id=node.node_id,
                        node_type=node.node_type,
                        status=ExecutionStatus.FAILED,
                        duration_ms=round((time.perf_counter() - start) * 1000.0, 3),
                        input_summary=expr,
                        error=tool_res.error,
                    )
                return NodeTrace(
                    node_id=node.node_id,
                    node_type=node.node_type,
                    status=ExecutionStatus.SUCCESS,
                    duration_ms=round((time.perf_counter() - start) * 1000.0, 3),
                    input_summary=tool_res.expression,
                    output_summary=f"Result = {tool_res.output}",
                    metadata={"numeric_value": tool_res.numeric_value},
                )

            if node.node_type in (NodeType.LIGHTWEIGHT_MODEL, NodeType.ADVANCED_MODEL, NodeType.SYNTHESIS, NodeType.VISION):
                is_vision = node.node_type == NodeType.VISION
                tier_str = node.config.get("tier")
                if tier_str:
                    tier = ModelTier(tier_str)
                elif node.node_type == NodeType.ADVANCED_MODEL:
                    tier = ModelTier.ADVANCED
                elif is_vision:
                    tier = ModelTier.VISION
                else:
                    tier = ModelTier.LIGHTWEIGHT

                prompt = self._build_model_prompt(
                    query=query,
                    retrieval_result=state["retrieval_result"],
                    tool_result=state["tool_result"],
                    is_synthesis=(node.node_type == NodeType.SYNTHESIS),
                )
                req = ModelRequest(
                    prompt=prompt,
                    tier=tier,
                    max_tokens=512 if tier == ModelTier.LIGHTWEIGHT else 1024,
                    image_bytes=state.get("image_bytes") if is_vision else None,
                    image_mime_type=state.get("image_mime_type") if is_vision else None,
                )
                resp = self.model_manager.invoke(req, budget_tracker=budget_tracker)
                with state["lock"]:
                    state["total_cost_usd"] += resp.estimated_cost_usd
                    if not resp.success:
                        state["failures"].append(f"{node.node_id} failed: {resp.error}")
                    else:
                        state["answer_text"] = resp.text
                        state["model_succeeded"] = True
                if not resp.success:
                    return NodeTrace(
                        node_id=node.node_id,
                        node_type=node.node_type,
                        status=ExecutionStatus.FAILED,
                        duration_ms=round((time.perf_counter() - start) * 1000.0, 3),
                        input_summary=f"tier={tier.value}",
                        error=resp.error,
                        metadata={"model_id": resp.model_id, "provider": resp.provider},
                    )
                return NodeTrace(
                    node_id=node.node_id,
                    node_type=node.node_type,
                    status=ExecutionStatus.SUCCESS,
                    duration_ms=round((time.perf_counter() - start) * 1000.0, 3),
                    input_summary=(
                        f"tier={tier.value}, modality=image, mime={state.get('image_mime_type')}"
                        if is_vision
                        else f"tier={tier.value}, prompt_chars={len(prompt)}"
                    ),
                    output_summary=resp.text[:100],
                    metadata={
                        "model_id": resp.model_id,
                        "provider": resp.provider,
                        "input_tokens": resp.input_tokens,
                        "output_tokens": resp.output_tokens,
                        "cost_usd": resp.estimated_cost_usd,
                    },
                )

            if node.node_type == NodeType.VERIFICATION:
                if not state["model_succeeded"] or not state["answer_text"]:
                    ver = VerificationResult(
                        status="skipped",
                        explanation="Skipped verification because no candidate answer was produced.",
                    )
                    state["verification_result"] = ver
                    return NodeTrace(
                        node_id=node.node_id,
                        node_type=node.node_type,
                        status=ExecutionStatus.SKIPPED,
                        duration_ms=round((time.perf_counter() - start) * 1000.0, 3),
                        output_summary="Skipped (no candidate answer)",
                    )

                tier = ModelTier(node.config.get("tier", ModelTier.LIGHTWEIGHT.value))
                ver_prompt = self._build_verification_prompt(
                    query=query,
                    candidate_answer=state["answer_text"],
                    retrieval_result=state["retrieval_result"],
                    tool_result=state["tool_result"],
                )
                resp = self.model_manager.invoke(
                    ModelRequest(prompt=ver_prompt, tier=tier, max_tokens=256, temperature=0.0),
                    budget_tracker=budget_tracker,
                )
                state["total_cost_usd"] += resp.estimated_cost_usd
                if not resp.success:
                    ver = VerificationResult(
                        status="uncertain",
                        issues=[resp.error or "Verification call failed"],
                        explanation="Verification model call failed; marked uncertain.",
                        model_used=resp.model_id,
                    )
                    state["verification_result"] = ver
                    state["failures"].append(f"{node.node_id} failed: {resp.error}")
                    return NodeTrace(
                        node_id=node.node_id,
                        node_type=node.node_type,
                        status=ExecutionStatus.FAILED,
                        duration_ms=round((time.perf_counter() - start) * 1000.0, 3),
                        error=resp.error,
                    )

                ver = self._parse_verification(resp.text, resp.model_id)
                state["verification_result"] = ver
                return NodeTrace(
                    node_id=node.node_id,
                    node_type=node.node_type,
                    status=ExecutionStatus.SUCCESS,
                    duration_ms=round((time.perf_counter() - start) * 1000.0, 3),
                    output_summary=f"status={ver.status}",
                    metadata={"model_id": resp.model_id, "status": ver.status},
                )

            if node.node_type == NodeType.CONFIDENCE:
                conf = self.confidence_estimator.estimate(
                    analysis=analysis,
                    answer_text=state["answer_text"],
                    model_succeeded=state["model_succeeded"],
                    retrieval_result=state["retrieval_result"],
                    tool_result=state["tool_result"],
                    verification_result=state["verification_result"],
                )
                state["confidence"] = conf
                return NodeTrace(
                    node_id=node.node_id,
                    node_type=node.node_type,
                    status=ExecutionStatus.SUCCESS,
                    duration_ms=round((time.perf_counter() - start) * 1000.0, 3),
                    output_summary=f"score={conf.score:.3f}, escalate={conf.should_escalate}",
                    metadata={"score": conf.score, "is_calibrated": conf.is_calibrated},
                )

        except Exception as exc:  # noqa: BLE001
            state["failures"].append(f"Unhandled exception in {node.node_id}: {exc}")
            return NodeTrace(
                node_id=node.node_id,
                node_type=node.node_type,
                status=ExecutionStatus.FAILED,
                duration_ms=round((time.perf_counter() - start) * 1000.0, 3),
                error=str(exc),
            )

        return NodeTrace(
            node_id=node.node_id,
            node_type=node.node_type,
            status=ExecutionStatus.SKIPPED,
            duration_ms=0.0,
        )

    @staticmethod
    def _build_model_prompt(
        *,
        query: str,
        retrieval_result: RetrievalResult | None,
        tool_result: ToolResult | None,
        is_synthesis: bool,
    ) -> str:
        sections: list[str] = []
        if is_synthesis:
            sections.append("Synthesize a clear final answer using the evidence below.")
        sections.append(f"Query: {query}")

        if retrieval_result and retrieval_result.hits:
            ev_lines = ["Retrieved Evidence:"]
            for hit in retrieval_result.hits:
                ev_lines.append(f"[{hit.doc_id} | {hit.citation}] {hit.content}")
            sections.append("\n".join(ev_lines))

        if tool_result and tool_result.success:
            sections.append(f"Calculator Result: {tool_result.expression} = {tool_result.output}")

        return "\n\n".join(sections)

    @staticmethod
    def _build_verification_prompt(
        *,
        query: str,
        candidate_answer: str,
        retrieval_result: RetrievalResult | None,
        tool_result: ToolResult | None,
    ) -> str:
        parts = [
            "Verification Task: Verify the candidate answer for accuracy and grounding.",
            f"Query: {query}",
            f"Candidate Answer: {candidate_answer}",
        ]
        if retrieval_result and retrieval_result.hits:
            parts.append(
                "Evidence: "
                + " | ".join(f"[{h.doc_id}] {h.content}" for h in retrieval_result.hits)
            )
        if tool_result and tool_result.success:
            parts.append(f"Calculator Result: {tool_result.expression} = {tool_result.output}")
        parts.append("Reply with STATUS: VERIFIED | UNCERTAIN | CONTRADICTED, ISSUES, and EXPLANATION.")
        return "\n".join(parts)

    @staticmethod
    def _parse_verification(text: str, model_id: str) -> VerificationResult:
        upper = text.upper()
        if "CONTRADICTED" in upper:
            status = "contradicted"
        elif "UNCERTAIN" in upper:
            status = "uncertain"
        elif "VERIFIED" in upper:
            status = "verified"
        else:
            status = "uncertain"
        return VerificationResult(
            status=status,
            explanation=text.strip()[:300],
            model_used=model_id,
        )
