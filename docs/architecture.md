# NeuroRoute Architecture Decisions (SNH-AI-02)

Date: 2026-12-08

## 1. Design Philosophy

NeuroRoute replaces fixed `Input -> Model -> Output` pipelines with a query-specific, budget-aware execution graph constructed at runtime:

```text
Query -> QueryAnalyzer -> DynamicGraphBuilder -> GraphExecutor -> ConfidenceEstimator -> [Conditional Escalation] -> TelemetryStore
```

## 2. Key Architectural Decisions

1. **Zero-API-Call Query Analyzer (`neuroroute/analyzer.py`)**:
   - Classifies complexity (`simple`, `moderate`, `complex`), reasoning, retrieval, tool, multimodal flags, risk (`low`, `medium`, `high`), and computational budget in < 1 ms using deterministic lexical and structural signals.
   - Avoids paying an LLM call just to route a simple query.

2. **Runtime Graph Composition (`neuroroute/graph.py`)**:
   - `DynamicGraphBuilder` composes nodes (`retrieval`, `calculator`, `lightweight_model`, `advanced_model`, `synthesis`, `verification`, `confidence`) and conditional edges (`if_escalate`) per query rather than selecting from 3 fixed templates.
   - `GraphExecutor` enforces `max_model_calls`, `max_tokens`, `max_latency_ms`, and `max_escalations` via `BudgetTracker`, isolating node exceptions into structured `NodeTrace` failures.

3. **Provider-Independent Model Layer (`neuroroute/providers.py`)**:
   - Abstract `ModelProvider` interface with lazy-initialized `GroqProvider`, `GeminiProvider`, and deterministic offline `MockModelProvider`.
   - Timeouts, exponential-backoff retries, and API key lookup from environment variables.

4. **FAISS Retrieval with Safe Fallback (`neuroroute/retrieval.py`)**:
   - Uses a deterministic 256-dim `LocalDenseEmbedder` (word unigrams/bigrams + char 3-grams, L2-normalized) with `faiss.IndexFlatIP` so retrieval runs offline with zero model-weight downloads.
   - Automatically falls back to an exact NumPy inner-product index (`_NumpyFlatIPIndex`) if native FAISS DLLs are blocked by OS Application Control policies.

5. **AST-Only Safe Calculator (`neuroroute/tools.py`)**:
   - Evaluates arithmetic expressions using `ast.parse(..., mode="eval")` with a strict whitelist of AST nodes, binary/unary operators, and math functions. Prohibits `eval()`, `exec()`, attribute access, and oversized exponents (`> 1000`).

6. **Non-Calibrated Heuristic Confidence (`neuroroute/confidence.py`)**:
   - Combines measurable signals (`response_completeness`, `retrieval_relevance`, `tool_execution_status`, `verification_status`, `evidence_availability`) into a heuristic quality score (`is_calibrated=False`), explicitly never presented as a calibrated probability.

7. **SQLite Telemetry & Fixed Baseline (`neuroroute/telemetry.py`, `neuroroute/baseline.py`)**:
   - Persists full `ExecutionResult` payloads and indexed summary columns in SQLite for Phase 2 Streamlit visualization.
   - `FixedBaselinePipeline` always runs `Retrieval -> Advanced Model -> Verification -> Confidence` on every query for apples-to-apples comparison.
