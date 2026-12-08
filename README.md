# NeuroRoute — Self-Optimizing AI Inference Architecture (`SNH-AI-02`)

Built for **SpectoV National Hackathon 2026 (SNH'26)** — AI Track (`SNH-AI-02`).  
Phase 1 (Core Engine), Phase 2 (Control Plane UI), and Phase 3 (Live Verification, Multimodal Vision & Evaluation) completed: **2026-12-08**.

---

## Project Overview

Modern AI applications typically route every request through a static, expensive pipeline (`Retrieval -> Large Model -> Verification`). Simple queries waste latency and tokens, while complex or risky queries lack targeted tool use, verification, or escalation.

**NeuroRoute** is a self-optimizing AI inference control plane that analyzes each incoming query at runtime, constructs a query-specific directed acyclic execution graph (DAG), executes independent evidence nodes concurrently, estimates heuristic response quality, and triggers bounded escalation only when warranted.

## Problem Statement (`SNH-AI-02`)

Official challenge: dynamically decide per input which model should run, whether retrieval is necessary, whether vision/audio processing is required, whether an external tool should be invoked, whether another model should verify the result, how much computational budget to allocate, and when to stop reasoning—achieving measurable improvement over a fixed pipeline.

## Proposed Solution & Original Contributions

1. **Runtime Query-Specific DAG Construction (`DynamicGraphBuilder`)**: Builds distinct execution graphs per query across 8 node types (`lightweight_model`, `advanced_model`, `vision`, `retrieval`, `calculator`, `synthesis`, `verification`, `confidence`).
2. **Concurrent Evidence Gathering (`GraphExecutor`)**: Executes independent root nodes (e.g., `FAISS/NumPy Retrieval || AST SafeCalculator`) in parallel with thread-safe state synchronization before converging on synthesis.
3. **Strict Budget Enforcement (`BudgetTracker`)**: Enforces `max_model_calls`, `max_tokens`, `max_latency_ms`, and `max_escalations` across primary calls, retries, explicit live fallbacks, and escalations.
4. **Honest Heuristic Confidence (`ConfidenceEstimator`)**: Computes a multi-signal quality score (`is_calibrated=False`, explicitly labeled heuristic) from response completeness, retrieval relevance, tool execution, verification status, and evidence availability.
5. **Multimodal Vision Routing**: Validates PNG/JPEG/WEBP image uploads (up to 4 MB), detects image modality, and routes to a vision-capable model (`gemini-3.5-flash-lite` or `mock-vision-v1`) with full node tracing.
6. **Observability Control Plane**: FastAPI SSE streaming backend + React/TypeScript UI (`Inference Playground`, `Execution Inspector`, `Benchmark Lab`, `Settings`) backed by SQLite telemetry.

## Architecture Diagram

```text
  User Query (+ optional PNG/JPEG/WEBP image)
       │
       ▼
  QueryAnalyzer (complexity, risk, retrieval/tool/modality cues, budget)
       │
       ▼
  DynamicGraphBuilder (constructs runtime DAG)
       ├──► [Parallel Evidence] FAISS/NumPy Retrieval  ||  AST SafeCalculator
       │                                │
       ▼                                ▼
  Primary Node (Lightweight / Advanced / Synthesis / Vision)
       │
       ├──► (if medium/high risk or complex) Verification Node
       ▼
  Heuristic Confidence Check (is_calibrated = False)
       │
       ├── score >= threshold ──► Final ExecutionResult + SQLite Telemetry
       │
       └── score < threshold & budget allows ──► Escalation (Advanced -> Verify -> Post-Conf)
```

## Technology Stack

- **Backend & Inference:** Python 3.14, FastAPI, Uvicorn, Pydantic v2, `groq`, `google-genai`
- **Retrieval & Tools:** Local L2-normalized dense embedder, FAISS (`IndexFlatIP` with exact NumPy fallback), AST-whitelisted `SafeCalculator`
- **Persistence:** SQLite (`data/telemetry.db`)
- **Frontend:** React 19, TypeScript, Vite, Tailwind CSS, `@xyflow/react` (React Flow), `recharts`, `lucide-react`
- **Testing:** `pytest` (25 unit, integration, security, and regression tests)

---

## Windows Installation & Startup

### Quick Start (Recommended)

```powershell
# 1. Create and activate virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install Python dependencies
python -m pip install -r requirements.txt

# 3. Configure environment variables
Copy-Item .env.example .env
# Edit .env to add GROQ_API_KEY and/or GEMINI_API_KEY (or leave NEUROROUTE_PROVIDER=mock for offline mode)

# 4. Build frontend & launch Control Plane
.\start_neuroroute.ps1
```

Open `http://127.0.0.1:8000` in your browser.

### Manual Commands

```powershell
# Run all 25 automated tests
python -m pytest -v

# Run 25-query benchmark CLI
python -m benchmarks.evaluate

# Build frontend manually
cd frontend
npm.cmd install
npm.cmd run build
cd ..

# Start FastAPI server
python -m uvicorn neuroroute.api:app --host 127.0.0.1 --port 8000
```

---

## Environment Variables

| Variable | Default | Description |
| :--- | :--- | :--- |
| `NEUROROUTE_PROVIDER` | `mock` | Active provider: `mock`, `groq`, or `gemini` |
| `NEUROROUTE_FALLBACK_PROVIDER` | *(none)* | Optional secondary live provider (`groq` or `gemini`) |
| `NEUROROUTE_LIGHTWEIGHT_MODEL` | `openai/gpt-oss-20b` | Lightweight tier model ID |
| `NEUROROUTE_ADVANCED_MODEL` | `openai/gpt-oss-120b` | Advanced tier model ID |
| `NEUROROUTE_VISION_MODEL` | `gemini-3.5-flash-lite` | Vision model ID for image inputs |
| `GROQ_API_KEY` | *(empty)* | Groq API key (never committed or sent to frontend) |
| `GEMINI_API_KEY` | *(empty)* | Gemini API key (required for Gemini or Vision routing) |
| `NEUROROUTE_REQUEST_TIMEOUT_S` | `20.0` | Provider HTTP timeout in seconds |
| `NEUROROUTE_MAX_RETRIES` | `2` | Bounded retries per provider call |
| `NEUROROUTE_DEFAULT_MAX_MODEL_CALLS` | `4` | Max model calls per query |
| `NEUROROUTE_DEFAULT_TOKEN_BUDGET` | `4096` | Token budget per query |
| `NEUROROUTE_CONFIDENCE_THRESHOLD` | `0.65` | Heuristic score below which escalation triggers |
| `NEUROROUTE_DB_PATH` | `data/telemetry.db` | SQLite telemetry database path |
| `NEUROROUTE_KB_PATH` | `data/knowledge_base.json` | Curated knowledge base JSON path |

---

## Verified Live Benchmark Results

Full methodology and caveats are documented in [`docs/EVALUATION.md`](docs/EVALUATION.md) and [`docs/REQUIREMENTS_MATRIX.md`](docs/REQUIREMENTS_MATRIX.md).

### Live Groq 25-Query Benchmark (`openai/gpt-oss-20b` + `openai/gpt-oss-120b`)

| Metric | Adaptive | Fixed Baseline | Delta |
| :--- | :---: | :---: | :---: |
| **Correctness** | **20 / 25 (80.0%)** | 19 / 25 (76.0%) | +4.0 pp |
| **Failure Rate** | 0.0% | 0.0% | — |
| **Avg Latency** | **2,843.95 ms** | 5,719.52 ms | **-50.3%** |
| **Median Latency** | **796.57 ms** | 3,838.29 ms | **-79.2%** |
| **Model Calls** | **39** | 50 | **-22.0%** |
| **Total Tokens** | **24,213** | 31,677 | **-23.6%** |
| **Est. Cost (USD)** | **\$0.008411** | \$0.013413 | **-37.3%** |

### Live Gemini 5-Query Subset (`gemini-3.5-flash-lite` + `gemini-3.5-flash`)

- **Correctness:** 4/5 (80.0%) for both Adaptive and Baseline (0% failures)
- **Avg Latency:** Adaptive `5,614.0 ms` vs Baseline `54,268.9 ms` (**-89.7%**)
- **Total Tokens:** Adaptive `236` vs Baseline `1,002` (**-76.4%**)
- **Est. Cost:** Adaptive `\$0.000054` vs Baseline `\$0.000236` (**-77.3%**)

---

## Screenshots

1. **Inference Playground (Live Groq Execution):** [`docs/screenshots/01_playground_live.png`](docs/screenshots/01_playground_live.png)
2. **Complex Adaptive Execution Graph (`[retrieval || calculator] -> synthesis`):** [`docs/screenshots/02_adaptive_graph.png`](docs/screenshots/02_adaptive_graph.png)
3. **Execution Inspector (Graph Replay & Trace Waterfall):** [`docs/screenshots/03_execution_inspector.png`](docs/screenshots/03_execution_inspector.png)
4. **Benchmark Lab (25-Query Live Comparison):** [`docs/screenshots/04_benchmark_lab.png`](docs/screenshots/04_benchmark_lab.png)
5. **Settings & Provider Status:** [`docs/screenshots/05_settings_providers.png`](docs/screenshots/05_settings_providers.png)

---

## Hackathon Submission

- **Track:** SpectoV National Hackathon 2026 (SNH'26) — AI Track (`SNH-AI-02`)
- **Final Presentation:** [`docs/presentation/NeuroRoute.pptx`](docs/presentation/NeuroRoute.pptx)
- **Compliance & Evaluation:** [`docs/REQUIREMENTS_MATRIX.md`](docs/REQUIREMENTS_MATRIX.md) | [`docs/EVALUATION.md`](docs/EVALUATION.md)

---

## Known Limitations

- **Keyword Correctness Metric:** Benchmark grading checks deterministic keyword presence rather than semantic LLM-as-a-judge scoring.
- **Heuristic Confidence:** `ConfidenceEstimator` is explicitly uncalibrated (`is_calibrated=False`) and relies on measurable execution signals.
- **Rule-Based Query Analyzer:** Routing cues are deterministic rules; novel phrasing may start on a lightweight tier and rely on confidence-based escalation.
- **Modality Scope:** Image inputs (PNG/JPEG/WEBP) are supported and verified; audio and video inputs are not implemented.
- **FAISS on Windows:** If native FAISS DLL loading is blocked by OS policy, `KnowledgeBase` automatically uses `_NumpyFlatIPIndex` (exact inner product).

---

## Disclosures

- **AI-Assisted Development:** Architecture scaffolding, implementation, tests, UI refinements, and documentation were developed with AI coding assistance and verified through automated `pytest` runs, live API preflight checks, live 25-query benchmarks, and browser inspection on **2026-12-08**.
- **Third-Party Technologies:** `fastapi`, `uvicorn`, `pydantic`, `pydantic-settings`, `python-dotenv`, `numpy`, `faiss-cpu`, `groq`, `google-genai`, `pytest`, `react`, `tailwindcss`, `@xyflow/react`, `recharts`, and `lucide-react`.
