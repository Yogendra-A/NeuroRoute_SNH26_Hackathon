# NeuroRoute Evaluation Methodology & Live Benchmark Results

Date: 2026-12-08  
Problem Statement: `SNH-AI-02` — NeuroRoute: Self-Optimizing AI Inference Architecture

---

## 1. Evaluation Methodology

To evaluate NeuroRoute fairly without inflating adaptive gains or weakening the comparison baseline:

- **Identical Queries:** Both `adaptive` and `baseline` pipelines run on the exact same 25 labeled queries in [`data/eval_queries.json`](../data/eval_queries.json).
- **Comparable Provider & Model Configuration:** Both pipelines share the same `Settings`, `ModelManager`, `KnowledgeBase`, and `ConfidenceEstimator` instances.
  - **Live Groq Configuration:** Lightweight = `openai/gpt-oss-20b`, Advanced = `openai/gpt-oss-120b`.
  - **Live Gemini Configuration (5-query subset):** Lightweight = `gemini-3.5-flash-lite`, Advanced = `gemini-3.5-flash`.
  - **Simulated Offline Configuration:** `mock-lightweight-v1` and `mock-advanced-v1`.
- **Fair Baseline Design:** The fixed baseline (`FixedBaselinePipeline`) executes `Retrieval (top_k=3) -> Advanced Model -> Verification -> Confidence` on every query. It is not artificially slowed down, throttled, or given degraded prompts.
- **Transparent Correctness Criteria:** Every query has explicit `expected_keywords` (all required) or `expected_any_keywords` (at least one required) checked deterministically via `check_correctness()` in [`benchmarks/evaluate.py`](../benchmarks/evaluate.py).
- **Dataset Coverage (25 Queries):**
  - `simple_factual` (4)
  - `math_calculation` (3)
  - `kb_retrieval` (4)
  - `multi_step_reasoning` (3)
  - `retrieval_and_calculation` (3)
  - `unanswerable` (2)
  - `ambiguous` (2)
  - `budget_constrained` (2)
  - `escalation_case` (2)

---

## 2. Live Benchmark Results — Groq (Full 25-Query Suite)

Saved artifact: [`benchmarks/results/live_groq_25.json`](../benchmarks/results/live_groq_25.json) (`data_mode: "live"`, `provider: "groq"`, `delay_s: 0.4`).

| Metric | Adaptive Pipeline | Fixed Baseline | Delta |
| :--- | :---: | :---: | :---: |
| **Total Queries** | 25 | 25 | — |
| **Correctness** | **20 / 25 (80.0%)** | 19 / 25 (76.0%) | +4.0 pp |
| **Failure Rate** | 0.0% (0/25) | 0.0% (0/25) | 0.0% |
| **Avg Latency** | **2,843.95 ms** | 5,719.52 ms | **-50.3%** |
| **Median Latency** | **796.57 ms** | 3,838.29 ms | **-79.2%** |
| **p95 Latency** | **13,283.57 ms** | 18,710.54 ms | -29.0% |
| **Total Model Calls** | **39** | 50 | **-22.0%** |
| **Total Tokens (In / Out)** | **24,213** (12,437 / 11,776) | 31,677 (17,242 / 14,435) | **-23.6%** |
| **Estimated Cost (USD)** | **\$0.0084109** | \$0.01341255 | **-37.3%** |
| **Escalations** | 2 (8.0%) | 0 (0.0%) | +2 |
| **Skipped Nodes (Total / Avg)** | 60 / 2.40 | 0 / 0.00 | +60 |

*Note on live rate limits:* During the 25-query Groq run, `openai/gpt-oss-120b` hit a transient `429` TPM rate limit on one attempt; `GroqProvider`'s bounded exponential retry recovered cleanly without failing the run.

---

## 3. Live Benchmark Subset — Gemini (5-Query Subset)

Saved artifact: [`benchmarks/results/live_gemini_subset_5.json`](../benchmarks/results/live_gemini_subset_5.json) (`data_mode: "live"`, `provider: "gemini"`, `delay_s: 0.5`).

| Metric | Adaptive Pipeline | Fixed Baseline | Delta |
| :--- | :---: | :---: | :---: |
| **Total Queries** | 5 | 5 | — |
| **Correctness** | 4 / 5 (80.0%) | 4 / 5 (80.0%) | 0.0 pp |
| **Failure Rate** | 0.0% (0/5) | 0.0% (0/5) | 0.0% |
| **Avg Latency** | **5,614.00 ms** | 54,268.94 ms | **-89.7%** |
| **Median Latency** | **6,384.81 ms** | 48,187.00 ms | **-86.7%** |
| **p95 Latency** | **8,797.70 ms** | 87,621.65 ms | -90.0% |
| **Total Model Calls** | **5** | 10 | **-50.0%** |
| **Total Tokens (In / Out)** | **236** (136 / 100) | 1,002 (811 / 191) | **-76.4%** |
| **Estimated Cost (USD)** | **\$0.0000536** | \$0.00023625 | **-77.3%** |

---

## 4. Simulated Offline Benchmark (25-Query Suite)

Saved artifact: [`benchmarks/results/simulated_mock_25.json`](../benchmarks/results/simulated_mock_25.json) (`data_mode: "simulated"`, `provider: "mock"`).

| Metric | Adaptive Pipeline | Fixed Baseline |
| :--- | :---: | :---: |
| **Total Queries** | 25 | 25 |
| **Correctness** | 17 / 25 (68.0%) | 11 / 25 (44.0%) |
| **Total Model Calls** | 39 | 50 |
| **Total Tokens** | 8,314 | 11,167 |
| **Estimated Cost (USD)** | \$0.00189732 | \$0.01007025 |
| **Escalations** | 2 | 0 |

---

## 5. Limitations & Honest Caveats

1. **Keyword-Based Correctness:** `check_correctness()` checks for required/expected keywords rather than semantic equivalence or human grading. On open-ended reasoning or unanswerable prompts, a valid answer can occasionally miss a specific keyword.
2. **Heuristic Confidence:** `ConfidenceEstimator` computes a deterministic weighted heuristic (`is_calibrated=False`). It is not a calibrated probability distribution.
3. **Rule-Based Analyzer:** `QueryAnalyzer` uses deterministic lexical, structural, and math-extraction cues rather than a learned classifier. Novel phrasings without matching cues may route to a simpler tier first and rely on confidence-based escalation.
4. **Pricing Estimates:** USD cost is calculated from `MODEL_PRICING_PER_1M` reference rates in `neuroroute/config.py` and actual API token counts; actual provider billing depends on account tier and free-tier quotas.
5. **Multimodal Scope:** Image attachments (`image/png`, `image/jpeg`, `image/webp`) are supported and routed to a vision-capable model (`gemini-3.5-flash-lite` or mock vision). Audio and video processing are not implemented and are not claimed.
