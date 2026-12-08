"""Benchmark runner comparing NeuroRoute adaptive execution against the fixed baseline."""

from __future__ import annotations

import json
import math
import statistics
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from neuroroute.config import Settings
from neuroroute.engine import NeuroRouteEngine
from neuroroute.schemas import ExecutionResult, ExecutionStatus
from neuroroute.telemetry import TelemetryStore


def check_correctness(
    answer: str,
    expected_keywords: list[str] | None = None,
    expected_any_keywords: list[str] | None = None,
) -> bool:
    """Check whether expected keyword criteria appear in the model answer."""
    lowered = answer.lower()
    if expected_keywords:
        if not all(kw.lower() in lowered for kw in expected_keywords):
            return False
    if expected_any_keywords:
        if not any(kw.lower() in lowered for kw in expected_any_keywords):
            return False
    return bool(expected_keywords or expected_any_keywords)


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(ordered[0], 3)
    idx = (len(ordered) - 1) * (pct / 100.0)
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return round(ordered[lo], 3)
    frac = idx - lo
    return round(ordered[lo] * (1.0 - frac) + ordered[hi] * frac, 3)


def run_benchmark(
    eval_path: Path | None = None,
    settings: Settings | None = None,
    persist: bool = False,
    max_queries: int | None = None,
    delay_s: float = 0.0,
    save_path: Path | None = None,
) -> dict:
    """Run labeled evaluation queries through both adaptive and baseline pipelines."""
    repo_root = Path(__file__).resolve().parent.parent
    dataset_path = eval_path or (repo_root / "data" / "eval_queries.json")
    items = json.loads(dataset_path.read_text(encoding="utf-8"))
    if max_queries is not None:
        items = items[:max_queries]

    cfg = settings or Settings()
    if persist:
        engine = NeuroRouteEngine(settings=cfg)
    else:
        tmp_db = Path(tempfile.mkdtemp()) / "bench_telemetry.db"
        engine = NeuroRouteEngine(settings=cfg, telemetry=TelemetryStore(tmp_db))

    records: list[dict] = []
    for idx, item in enumerate(items):
        adaptive_res = engine.run(
            item["query"],
            persist=persist,
            max_model_calls=item.get("max_model_calls"),
            max_tokens=item.get("max_tokens"),
            confidence_threshold=item.get("confidence_threshold"),
        )
        if delay_s > 0 and cfg.provider != "mock":
            time.sleep(delay_s)

        baseline_res = engine.run_baseline(item["query"], persist=persist)
        if delay_s > 0 and cfg.provider != "mock" and idx < len(items) - 1:
            time.sleep(delay_s)

        expected = item.get("expected_keywords")
        expected_any = item.get("expected_any_keywords")
        records.append(
            {
                "id": item["id"],
                "category": item["category"],
                "query": item["query"],
                "adaptive": _summarize_result(adaptive_res, expected, expected_any),
                "baseline": _summarize_result(baseline_res, expected, expected_any),
            }
        )

    agg = _aggregate(records)
    report = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "provider": cfg.provider,
        "data_mode": "simulated" if cfg.provider == "mock" else "live",
        "lightweight_model": cfg.resolve_model_id("lightweight"),
        "advanced_model": cfg.resolve_model_id("advanced"),
        "dataset": str(dataset_path.name),
        "items": records,
        "summary": agg,
    }

    if save_path is not None:
        save_path.parent.mkdir(parents=True, exist_ok=True)
        save_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    return report


def _summarize_result(
    res: ExecutionResult,
    expected_keywords: list[str] | None,
    expected_any_keywords: list[str] | None,
) -> dict:
    return {
        "status": res.status.value,
        "latency_ms": res.total_latency_ms,
        "model_calls": res.model_calls,
        "input_tokens": res.input_tokens,
        "output_tokens": res.output_tokens,
        "estimated_cost_usd": res.estimated_cost_usd,
        "executed_nodes": res.executed_nodes,
        "skipped_nodes": res.skipped_nodes,
        "escalations": len(res.escalations),
        "failures": len(res.failures),
        "failed": res.status == ExecutionStatus.FAILED,
        "correct": check_correctness(res.final_answer, expected_keywords, expected_any_keywords),
    }


def _aggregate(records: list[dict]) -> dict:
    n = max(1, len(records))
    summary = {}
    for mode in ("adaptive", "baseline"):
        latencies = [float(r[mode]["latency_ms"]) for r in records]
        total_in = sum(r[mode]["input_tokens"] for r in records)
        total_out = sum(r[mode]["output_tokens"] for r in records)
        total_esc = sum(r[mode]["escalations"] for r in records)
        total_fail = sum(1 for r in records if r[mode]["failed"])
        total_skipped = sum(len(r[mode]["skipped_nodes"]) for r in records)
        correct_cnt = sum(1 for r in records if r[mode]["correct"])
        summary[mode] = {
            "total_queries": len(records),
            "correct_count": correct_cnt,
            "correctness_rate": round(correct_cnt / n, 4),
            "failure_count": total_fail,
            "failure_rate": round(total_fail / n, 4),
            "avg_latency_ms": round(sum(latencies) / n, 3),
            "median_latency_ms": round(statistics.median(latencies), 3) if latencies else 0.0,
            "p95_latency_ms": _percentile(latencies, 95.0),
            "total_model_calls": sum(r[mode]["model_calls"] for r in records),
            "total_input_tokens": total_in,
            "total_output_tokens": total_out,
            "total_tokens": total_in + total_out,
            "total_cost_usd": round(sum(r[mode]["estimated_cost_usd"] for r in records), 8),
            "total_escalations": total_esc,
            "escalation_rate": round(total_esc / n, 4),
            "total_skipped_nodes": total_skipped,
            "avg_skipped_nodes": round(total_skipped / n, 2),
        }
    return summary


if __name__ == "__main__":
    report = run_benchmark()
    print(json.dumps(report["summary"], indent=2))
    print("\nPer-query breakdown:")
    for row in report["items"]:
        a = row["adaptive"]
        b = row["baseline"]
        print(
            f"[{row['id']} | {row['category']}] "
            f"Adaptive(calls={a['model_calls']}, cost=${a['estimated_cost_usd']:.6f}, nodes={a['executed_nodes']}, ok={a['correct']}) | "
            f"Baseline(calls={b['model_calls']}, cost=${b['estimated_cost_usd']:.6f}, ok={b['correct']})"
        )
