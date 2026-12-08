"""SQLite telemetry persistence for NeuroRoute execution history."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from neuroroute.schemas import ExecutionResult


class TelemetryStore:
    """Stores and queries execution graphs, traces, escalations, and metrics in SQLite."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS runs (
                    run_id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    query TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    status TEXT NOT NULL,
                    complexity TEXT,
                    risk_level TEXT,
                    model_calls INTEGER NOT NULL,
                    input_tokens INTEGER NOT NULL,
                    output_tokens INTEGER NOT NULL,
                    total_latency_ms REAL NOT NULL,
                    estimated_cost_usd REAL NOT NULL,
                    confidence_score REAL,
                    escalation_count INTEGER NOT NULL,
                    failure_count INTEGER NOT NULL,
                    executed_nodes_json TEXT NOT NULL,
                    skipped_nodes_json TEXT NOT NULL,
                    result_json TEXT NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_runs_created_at ON runs(created_at DESC)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_runs_mode ON runs(mode)"
            )

    def record_run(self, result: ExecutionResult) -> None:
        """Persist a full ExecutionResult to SQLite."""
        complexity = result.analysis.complexity.value if result.analysis else None
        risk_level = result.analysis.risk_level.value if result.analysis else None
        conf_score = result.confidence.score if result.confidence else None

        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO runs (
                    run_id, created_at, query, mode, status, complexity, risk_level,
                    model_calls, input_tokens, output_tokens, total_latency_ms,
                    estimated_cost_usd, confidence_score, escalation_count, failure_count,
                    executed_nodes_json, skipped_nodes_json, result_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    result.run_id,
                    result.created_at,
                    result.query,
                    result.mode,
                    result.status.value,
                    complexity,
                    risk_level,
                    result.model_calls,
                    result.input_tokens,
                    result.output_tokens,
                    result.total_latency_ms,
                    result.estimated_cost_usd,
                    conf_score,
                    len(result.escalations),
                    len(result.failures),
                    json.dumps(result.executed_nodes),
                    json.dumps(result.skipped_nodes),
                    result.model_dump_json(),
                ),
            )

    def get_run(self, run_id: str) -> ExecutionResult | None:
        """Retrieve a single ExecutionResult by run_id."""
        with self._connect() as conn:
            row = conn.execute("SELECT result_json FROM runs WHERE run_id = ?", (run_id,)).fetchone()
        if row is None:
            return None
        return ExecutionResult.model_validate_json(row["result_json"])

    def list_runs(self, limit: int = 50, mode: str | None = None) -> list[dict[str, Any]]:
        """List recent run summaries for dashboard tables."""
        query = (
            "SELECT run_id, created_at, query, mode, status, complexity, risk_level, "
            "model_calls, input_tokens, output_tokens, total_latency_ms, "
            "estimated_cost_usd, confidence_score, escalation_count, failure_count, "
            "executed_nodes_json, skipped_nodes_json, result_json "
            "FROM runs "
        )
        params: list[Any] = []
        if mode is not None:
            query += "WHERE mode = ? "
            params.append(mode)
        query += "ORDER BY created_at DESC LIMIT ?"
        params.append(limit)

        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()

        results: list[dict[str, Any]] = []
        for r in rows:
            item = dict(r)
            item["executed_nodes"] = json.loads(item.pop("executed_nodes_json"))
            item["skipped_nodes"] = json.loads(item.pop("skipped_nodes_json"))
            raw_json = item.pop("result_json", None)
            provider = "mock"
            data_mode = "simulated"
            if raw_json:
                try:
                    parsed = json.loads(raw_json)
                    provider = parsed.get("provider") or "mock"
                    if not parsed.get("provider"):
                        # Infer from node trace metadata for legacy Phase 1/2 rows
                        for tr in parsed.get("node_traces", []):
                            mid = str(tr.get("metadata", {}).get("model_id", ""))
                            if "gpt-oss" in mid or "llama" in mid:
                                provider = "groq"
                                break
                            if "gemini" in mid:
                                provider = "gemini"
                                break
                    data_mode = parsed.get("data_mode") or ("simulated" if provider == "mock" else "live")
                except Exception:  # noqa: BLE001
                    pass
            item["provider"] = provider
            item["data_mode"] = data_mode
            results.append(item)
        return results

    def get_summary_stats(self) -> dict[str, dict[str, Any]]:
        """Aggregate metrics grouped by mode (adaptive vs baseline) for dashboard KPIs."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT
                    mode,
                    COUNT(*) AS run_count,
                    AVG(total_latency_ms) AS avg_latency_ms,
                    AVG(estimated_cost_usd) AS avg_cost_usd,
                    SUM(estimated_cost_usd) AS total_cost_usd,
                    AVG(model_calls) AS avg_model_calls,
                    AVG(input_tokens + output_tokens) AS avg_total_tokens,
                    SUM(escalation_count) AS total_escalations,
                    SUM(failure_count) AS total_failures
                FROM runs
                GROUP BY mode
                """
            ).fetchall()

        summary: dict[str, dict[str, Any]] = {}
        for r in rows:
            summary[r["mode"]] = {
                "run_count": int(r["run_count"]),
                "avg_latency_ms": round(float(r["avg_latency_ms"] or 0.0), 3),
                "avg_cost_usd": round(float(r["avg_cost_usd"] or 0.0), 8),
                "total_cost_usd": round(float(r["total_cost_usd"] or 0.0), 8),
                "avg_model_calls": round(float(r["avg_model_calls"] or 0.0), 3),
                "avg_total_tokens": round(float(r["avg_total_tokens"] or 0.0), 2),
                "total_escalations": int(r["total_escalations"] or 0),
                "total_failures": int(r["total_failures"] or 0),
            }
        return summary
