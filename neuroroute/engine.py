"""High-level NeuroRoute engine orchestrating adaptive and baseline execution."""

from __future__ import annotations

from typing import Any, Callable

from neuroroute.analyzer import QueryAnalyzer
from neuroroute.baseline import FixedBaselinePipeline
from neuroroute.confidence import ConfidenceEstimator
from neuroroute.config import Settings, get_settings
from neuroroute.graph import DynamicGraphBuilder, GraphExecutor
from neuroroute.providers import ModelManager, ModelProvider
from neuroroute.retrieval import KnowledgeBase
from neuroroute.schemas import ExecutionResult
from neuroroute.telemetry import TelemetryStore
from neuroroute.tools import SafeCalculator


_ALLOWED_IMAGE_MIMES = {"image/png", "image/jpeg", "image/webp"}
_MAX_IMAGE_BYTES = 4 * 1024 * 1024  # 4 MB


class NeuroRouteEngine:
    """Facade combining query analysis, dynamic graph execution, baseline, and telemetry."""

    def __init__(
        self,
        settings: Settings | None = None,
        provider: ModelProvider | None = None,
        telemetry: TelemetryStore | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.model_manager = ModelManager(self.settings, provider=provider)
        self.knowledge_base = KnowledgeBase(self.settings.resolve_path(self.settings.kb_path))
        self.calculator = SafeCalculator()
        self.analyzer = QueryAnalyzer(self.settings)
        self.confidence_estimator = ConfidenceEstimator(threshold=self.settings.confidence_threshold)
        self.graph_builder = DynamicGraphBuilder()
        self.executor = GraphExecutor(
            model_manager=self.model_manager,
            knowledge_base=self.knowledge_base,
            calculator=self.calculator,
            confidence_estimator=self.confidence_estimator,
        )
        self.baseline = FixedBaselinePipeline(self.executor)
        self.telemetry = telemetry or TelemetryStore(self.settings.resolve_path(self.settings.db_path))

    def run(
        self,
        query: str,
        persist: bool = True,
        on_event: Callable[[dict[str, Any]], None] | None = None,
        max_model_calls: int | None = None,
        max_tokens: int | None = None,
        confidence_threshold: float | None = None,
        image_bytes: bytes | None = None,
        image_mime_type: str | None = None,
        image_filename: str | None = None,
    ) -> ExecutionResult:
        """Analyze query, construct dynamic graph, execute, and optionally record telemetry."""
        image_metadata: dict[str, Any] | None = None
        if image_bytes is not None:
            mime = (image_mime_type or "").lower().strip()
            if mime not in _ALLOWED_IMAGE_MIMES:
                raise ValueError(
                    f"Unsupported image MIME type '{mime}'. Allowed: {sorted(_ALLOWED_IMAGE_MIMES)}"
                )
            if len(image_bytes) == 0 or len(image_bytes) > _MAX_IMAGE_BYTES:
                raise ValueError(
                    f"Image size ({len(image_bytes)} bytes) must be between 1 and {_MAX_IMAGE_BYTES} bytes."
                )
            image_metadata = {
                "filename": (image_filename or "uploaded_image")[:128],
                "mime_type": mime,
                "size_bytes": len(image_bytes),
            }

        analysis = self.analyzer.analyze(query, has_image=(image_bytes is not None))
        if max_model_calls is not None:
            analysis.budget.max_model_calls = max_model_calls
        if max_tokens is not None:
            analysis.budget.max_tokens = max_tokens

        prev_threshold = self.confidence_estimator.threshold
        if confidence_threshold is not None:
            self.confidence_estimator.threshold = confidence_threshold
        try:
            graph = self.graph_builder.build(analysis)
            if on_event:
                on_event({"type": "graph_built", "analysis": analysis.model_dump(), "graph": graph.model_dump()})
            result = self.executor.execute(
                query=query,
                analysis=analysis,
                graph=graph,
                mode="adaptive",
                on_event=on_event,
                image_bytes=image_bytes,
                image_mime_type=image_mime_type,
                image_metadata=image_metadata,
            )
            if persist:
                self.telemetry.record_run(result)
            return result
        finally:
            self.confidence_estimator.threshold = prev_threshold

    def run_baseline(
        self,
        query: str,
        persist: bool = True,
        on_event: Callable[[dict[str, Any]], None] | None = None,
    ) -> ExecutionResult:
        """Execute the fixed baseline pipeline on the same query."""
        result = self.baseline.run(query, on_event=on_event)
        if persist:
            self.telemetry.record_run(result)
        return result

    def compare(self, query: str, persist: bool = True) -> tuple[ExecutionResult, ExecutionResult]:
        """Run both adaptive and baseline pipelines for side-by-side evaluation."""
        adaptive_res = self.run(query, persist=persist)
        baseline_res = self.run_baseline(query, persist=persist)
        return adaptive_res, baseline_res
