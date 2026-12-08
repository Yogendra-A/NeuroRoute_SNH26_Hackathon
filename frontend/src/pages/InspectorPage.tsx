import { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { fetchRunDetail, fetchRuns } from "../api";
import { ExecutionGraphView } from "../components/ExecutionGraphView";
import { MarkdownRenderer } from "../components/MarkdownRenderer";
import type { ExecutionResult, RunSummary } from "../types";

export function InspectorPage() {
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [modeFilter, setModeFilter] = useState<"all" | "adaptive" | "baseline">("all");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<ExecutionResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  async function loadRuns() {
    setLoading(true);
    setError(null);
    try {
      const list = await fetchRuns(50, modeFilter === "all" ? undefined : modeFilter);
      setRuns(list);
      if (list.length > 0 && (!selectedId || !list.some((r) => r.run_id === selectedId))) {
        setSelectedId(list[0].run_id);
      } else if (list.length === 0) {
        setSelectedId(null);
        setDetail(null);
      }
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadRuns();
  }, [modeFilter]);

  useEffect(() => {
    if (!selectedId) return;
    let cancelled = false;
    fetchRunDetail(selectedId)
      .then((res) => {
        if (!cancelled) setDetail(res);
      })
      .catch((err) => {
        if (!cancelled) setError((err as Error).message);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedId]);

  const maxNodeDuration = Math.max(
    1,
    ...(detail?.node_traces.map((t) => t.duration_ms) ?? [1]),
  );

  return (
    <div className="space-y-4 max-w-[1440px]">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1 rounded border border-[#232830] bg-[#111418] p-0.5">
          {(["all", "adaptive", "baseline"] as const).map((m) => (
            <button
              key={m}
              type="button"
              onClick={() => setModeFilter(m)}
              className={`px-2.5 py-1 rounded text-[12px] capitalize cursor-pointer ${
                modeFilter === m
                  ? "bg-[#1C2129] text-[#14B8A6] border border-[#303742]"
                  : "text-[#9AA4B2] hover:text-[#E6EAF0] border border-transparent"
              }`}
            >
              {m}
            </button>
          ))}
        </div>
        <button
          type="button"
          onClick={loadRuns}
          className="flex items-center gap-1.5 px-2.5 py-1.5 rounded border border-[#232830] bg-[#111418] hover:border-[#303742] text-[12px] text-[#9AA4B2] hover:text-[#E6EAF0] cursor-pointer"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh
        </button>
      </div>

      {error && (
        <div className="rounded border border-[#EF4444]/40 bg-[#EF4444]/10 px-3 py-2 text-[12px] text-[#EF4444]">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        {/* Run History Table */}
        <div className="xl:col-span-5 rounded-md border border-[#232830] bg-[#111418] overflow-hidden">
          <div className="px-3 py-2 border-b border-[#232830] text-[12px] uppercase tracking-wider font-medium text-[#9AA4B2]">
            Execution History ({runs.length})
          </div>
          <div className="max-h-[580px] overflow-y-auto divide-y divide-[#232830]">
            {loading ? (
              <div className="p-4 text-[12px] text-[#636D7B]">Loading telemetry...</div>
            ) : runs.length === 0 ? (
              <div className="p-4 text-[12px] text-[#636D7B]">
                No recorded runs yet. Execute a query in the Inference Playground.
              </div>
            ) : (
              runs.map((r) => {
                const selected = r.run_id === selectedId;
                return (
                  <button
                    key={r.run_id}
                    type="button"
                    onClick={() => setSelectedId(r.run_id)}
                    className={`w-full text-left px-3 py-2.5 transition-colors cursor-pointer ${
                      selected ? "bg-[#1C2129]" : "hover:bg-[#161A20]"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-[11px] text-[#14B8A6]">{r.run_id}</span>
                      <div className="flex items-center gap-1.5">
                        <span
                          className={`font-mono text-[9px] uppercase px-1.5 py-0.5 rounded border ${
                            r.data_mode === "live"
                              ? "border-[#14B8A6]/40 bg-[#14B8A6]/10 text-[#14B8A6]"
                              : "border-[#303742] bg-[#161A20] text-[#9AA4B2]"
                          }`}
                        >
                          {r.data_mode === "live" ? `LIVE (${r.provider ?? "api"})` : "SIMULATED"}
                        </span>
                        <span className="font-mono text-[10px] uppercase text-[#9AA4B2] border border-[#232830] px-1.5 py-0.5 rounded">
                          {r.mode}
                        </span>
                        <span
                          className={`font-mono text-[10px] uppercase ${
                            r.status === "failed"
                              ? "text-[#EF4444]"
                              : r.status === "escalated"
                                ? "text-[#F59E0B]"
                                : "text-[#22C55E]"
                          }`}
                        >
                          {r.status}
                        </span>
                      </div>
                    </div>
                    <div className="mt-1 text-[12px] text-[#E6EAF0] truncate">{r.query}</div>
                    <div className="mt-1 flex items-center gap-3 font-mono text-[10px] text-[#636D7B]">
                      <span>{r.total_latency_ms.toFixed(1)}ms</span>
                      <span>{r.model_calls} calls</span>
                      <span>${r.estimated_cost_usd.toFixed(6)}</span>
                      {r.escalation_count > 0 && (
                        <span className="text-[#F59E0B]">{r.escalation_count} esc</span>
                      )}
                    </div>
                  </button>
                );
              })
            )}
          </div>
        </div>

        {/* Trace Inspector */}
        <div className="xl:col-span-7 space-y-3">
          {!detail ? (
            <div className="rounded-md border border-[#232830] bg-[#111418] p-6 text-[13px] text-[#636D7B]">
              Select a run from the left to inspect its graph, node timings, escalations, and failures.
            </div>
          ) : (
            <>
              <div className="rounded-md border border-[#232830] bg-[#111418] p-3 space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="text-[12px] uppercase tracking-wider font-medium text-[#9AA4B2]">
                      Graph Replay
                    </span>
                    <span
                      className={`font-mono text-[10px] uppercase px-1.5 py-0.5 rounded border ${
                        detail.data_mode === "live"
                          ? "border-[#14B8A6]/40 bg-[#14B8A6]/10 text-[#14B8A6]"
                          : "border-[#303742] bg-[#161A20] text-[#9AA4B2]"
                      }`}
                    >
                      {detail.data_mode === "live"
                        ? `LIVE (${detail.provider ?? "api"})`
                        : `SIMULATED (${detail.provider ?? "mock"})`}
                    </span>
                  </div>
                  <span className="font-mono text-[11px] text-[#636D7B]">{detail.created_at}</span>
                </div>
                <ExecutionGraphView
                  graph={detail.graph}
                  traces={detail.node_traces}
                  executedNodeIds={detail.executed_nodes}
                  skippedNodeIds={detail.skipped_nodes}
                  heightClass="h-[290px]"
                />
              </div>

              {/* Final Answer Preview */}
              <div className="rounded-md border border-[#232830] bg-[#111418] p-3 space-y-1.5">
                <h3 className="text-[12px] uppercase tracking-wider font-medium text-[#9AA4B2]">
                  Recorded Response
                </h3>
                <div className="rounded border border-[#232830] bg-[#0B0D10] p-2.5 max-h-[180px] overflow-y-auto">
                  <MarkdownRenderer content={detail.final_answer || "—"} />
                </div>
              </div>

              {/* Node-level Timing & I/O */}
              <div className="rounded-md border border-[#232830] bg-[#111418] p-3 space-y-2">
                <h3 className="text-[12px] uppercase tracking-wider font-medium text-[#9AA4B2]">
                  Node Trace Waterfall
                </h3>
                <div className="space-y-2">
                  {detail.node_traces.map((t, i) => {
                    const pct = Math.max(4, Math.round((t.duration_ms / maxNodeDuration) * 100));
                    return (
                      <div
                        key={`${t.node_id}-${i}`}
                        className="rounded border border-[#232830] bg-[#0B0D10] p-2.5 space-y-1.5"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <div className="flex items-center gap-2">
                            <span className="font-mono text-[12px] font-medium text-[#E6EAF0]">
                              {t.node_id}
                            </span>
                            <span className="font-mono text-[10px] text-[#636D7B]">{t.node_type}</span>
                          </div>
                          <span className="font-mono text-[11px] text-[#14B8A6]">
                            {t.duration_ms.toFixed(2)} ms
                          </span>
                        </div>
                        <div className="h-1.5 w-full rounded bg-[#161A20] overflow-hidden">
                          <div
                            className={`h-full ${
                              t.status === "failed" ? "bg-[#EF4444]" : "bg-[#14B8A6]"
                            }`}
                            style={{ width: `${pct}%` }}
                          />
                        </div>
                        <div className="grid grid-cols-1 md:grid-cols-2 gap-2 font-mono text-[11px] text-[#9AA4B2]">
                          <div className="truncate">
                            <span className="text-[#636D7B]">IN: </span>
                            {t.input_summary || "—"}
                          </div>
                          <div className="truncate">
                            <span className="text-[#636D7B]">OUT: </span>
                            {t.output_summary || "—"}
                          </div>
                        </div>
                        {t.error && (
                          <div className="font-mono text-[11px] text-[#EF4444]">ERR: {t.error}</div>
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>

              {(detail.escalations.length > 0 || detail.failures.length > 0) && (
                <div className="rounded-md border border-[#232830] bg-[#111418] p-3 space-y-2">
                  <h3 className="text-[12px] uppercase tracking-wider font-medium text-[#9AA4B2]">
                    Escalations & Failures
                  </h3>
                  {detail.escalations.map((esc, idx) => (
                    <div
                      key={idx}
                      className="rounded border border-[#F59E0B]/30 bg-[#F59E0B]/10 px-2.5 py-1.5 font-mono text-[11px] text-[#F59E0B]"
                    >
                      {esc.from_node} -&gt; {esc.to_node} | before={esc.before_confidence.toFixed(3)}
                      {esc.after_confidence !== null ? `, after=${esc.after_confidence.toFixed(3)}` : ""} |{" "}
                      {esc.reason}
                    </div>
                  ))}
                  {detail.failures.map((f, idx) => (
                    <div
                      key={idx}
                      className="rounded border border-[#EF4444]/30 bg-[#EF4444]/10 px-2.5 py-1.5 font-mono text-[11px] text-[#EF4444]"
                    >
                      {f}
                    </div>
                  ))}
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
