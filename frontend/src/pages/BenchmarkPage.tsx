import { useEffect, useState } from "react";
import { FolderOpen, Play } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { fetchSavedBenchmarks, loadSavedBenchmark, runBenchmarkApi } from "../api";
import type { BenchmarkReport, SavedBenchmarkMeta } from "../types";

export function BenchmarkPage() {
  const [report, setReport] = useState<BenchmarkReport | null>(null);
  const [savedRuns, setSavedRuns] = useState<SavedBenchmarkMeta[]>([]);
  const [selectedFile, setSelectedFile] = useState<string>("live_groq_25.json");
  const [activeSourceLabel, setActiveSourceLabel] = useState<string>("");
  const [running, setRunning] = useState(false);
  const [loadingSaved, setLoadingSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchSavedBenchmarks()
      .then((res) => {
        setSavedRuns(res.runs);
        const defaultFile = res.canonical || res.runs[0]?.filename;
        if (defaultFile) {
          setSelectedFile(defaultFile);
          return loadSavedBenchmark(defaultFile).then((rep) => {
            setReport(rep);
            setActiveSourceLabel(
              defaultFile === "live_groq_25.json"
                ? `Saved Canonical (${defaultFile})`
                : `Saved (${defaultFile})`,
            );
          });
        }
        return undefined;
      })
      .catch(() => {
        // Non-fatal if no saved benchmarks exist yet
      });
  }, []);

  async function handleLoadSaved(filename: string) {
    if (!filename) return;
    setLoadingSaved(true);
    setError(null);
    try {
      const rep = await loadSavedBenchmark(filename);
      setReport(rep);
      setActiveSourceLabel(
        filename === "live_groq_25.json" ? `Saved Canonical (${filename})` : `Saved (${filename})`,
      );
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoadingSaved(false);
    }
  }

  async function handleRunBenchmark() {
    setRunning(true);
    setError(null);
    try {
      const res = await runBenchmarkApi(false);
      setReport(res);
      setActiveSourceLabel(`Fresh Run (${new Date().toLocaleTimeString()})`);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setRunning(false);
    }
  }

  const adaptive = report?.summary.adaptive;
  const baseline = report?.summary.baseline;

  const pctReduction = (adaptVal: number, baseVal: number): string => {
    if (!baseVal || baseVal <= 0) return "0.0%";
    const pct = ((baseVal - adaptVal) / baseVal) * 100;
    return `${pct >= 0 ? "-" : "+"}${Math.abs(pct).toFixed(1)}%`;
  };

  const overallComparisonData =
    adaptive && baseline
      ? [
          {
            metric: "Avg Latency (ms)",
            adaptivePct: baseline.avg_latency_ms > 0 ? Number(((adaptive.avg_latency_ms / baseline.avg_latency_ms) * 100).toFixed(1)) : 100,
            baselinePct: 100,
            adaptiveRaw: `${adaptive.avg_latency_ms.toFixed(1)} ms`,
            baselineRaw: `${baseline.avg_latency_ms.toFixed(1)} ms`,
          },
          {
            metric: "Est. Cost ($)",
            adaptivePct: baseline.total_cost_usd > 0 ? Number(((adaptive.total_cost_usd / baseline.total_cost_usd) * 100).toFixed(1)) : 100,
            baselinePct: 100,
            adaptiveRaw: `$${adaptive.total_cost_usd.toFixed(6)}`,
            baselineRaw: `$${baseline.total_cost_usd.toFixed(6)}`,
          },
          {
            metric: "Total Tokens",
            adaptivePct: baseline.total_tokens > 0 ? Number(((adaptive.total_tokens / baseline.total_tokens) * 100).toFixed(1)) : 100,
            baselinePct: 100,
            adaptiveRaw: `${adaptive.total_tokens}`,
            baselineRaw: `${baseline.total_tokens}`,
          },
          {
            metric: "Model Calls",
            adaptivePct: baseline.total_model_calls > 0 ? Number(((adaptive.total_model_calls / baseline.total_model_calls) * 100).toFixed(1)) : 100,
            baselinePct: 100,
            adaptiveRaw: `${adaptive.total_model_calls}`,
            baselineRaw: `${baseline.total_model_calls}`,
          },
        ]
      : [];

  const chartData =
    report?.items.map((item) => ({
      id: item.id,
      adaptiveCostMicro: Number((item.adaptive.estimated_cost_usd * 1_000_000).toFixed(2)),
      baselineCostMicro: Number((item.baseline.estimated_cost_usd * 1_000_000).toFixed(2)),
      adaptiveCalls: item.adaptive.model_calls,
      baselineCalls: item.baseline.model_calls,
    })) ?? [];

  return (
    <div className="space-y-4 max-w-[1440px]">
      {/* Control Header & Saved Benchmark Loader */}
      <div className="rounded-md border border-[#232830] bg-[#111418] p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-[14px] font-semibold text-[#E6EAF0]">
                Adaptive vs. Fixed Baseline Evaluation
              </h2>
              {report && (
                <span
                  className={`font-mono text-[10px] uppercase px-1.5 py-0.5 rounded border ${
                    report.data_mode === "live"
                      ? "border-[#14B8A6]/40 bg-[#14B8A6]/10 text-[#14B8A6]"
                      : "border-[#F59E0B]/40 bg-[#F59E0B]/10 text-[#F59E0B]"
                  }`}
                >
                  {report.data_mode === "live"
                    ? `LIVE (${report.provider})`
                    : `SIMULATED (${report.provider})`}
                </span>
              )}
              {activeSourceLabel && (
                <span className="font-mono text-[10px] text-[#9AA4B2] border border-[#232830] bg-[#0B0D10] px-1.5 py-0.5 rounded">
                  {activeSourceLabel}
                </span>
              )}
            </div>
            <p className="text-[12px] text-[#9AA4B2]">
              Compares identical queries in <code className="font-mono text-[#E6EAF0]">{report?.dataset ?? "data/eval_queries.json"}</code>.
              {report?.timestamp && (
                <span className="ml-2 font-mono text-[11px] text-[#636D7B]">
                  Run timestamp: {new Date(report.timestamp).toLocaleString()}
                </span>
              )}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {savedRuns.length > 0 && (
              <div className="flex items-center gap-1.5">
                <select
                  aria-label="Saved benchmark runs"
                  value={selectedFile}
                  onChange={(e) => {
                    setSelectedFile(e.target.value);
                    void handleLoadSaved(e.target.value);
                  }}
                  disabled={loadingSaved || running}
                  className="rounded border border-[#232830] bg-[#0B0D10] px-2.5 py-1.5 font-mono text-[11px] text-[#E6EAF0]"
                >
                  {savedRuns.map((sr) => (
                    <option key={sr.filename} value={sr.filename}>
                      {sr.is_canonical ? "[CANONICAL] " : ""}
                      {sr.filename} ({sr.data_mode.toUpperCase()} · {sr.provider} · {sr.total_queries}q)
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  onClick={() => handleLoadSaved(selectedFile)}
                  disabled={loadingSaved || running}
                  className="flex items-center gap-1 px-2.5 py-1.5 rounded border border-[#232830] bg-[#161A20] hover:border-[#303742] text-[12px] text-[#9AA4B2] hover:text-[#E6EAF0] cursor-pointer"
                >
                  <FolderOpen className="h-3.5 w-3.5" />
                  Load
                </button>
              </div>
            )}

            <button
              type="button"
              onClick={handleRunBenchmark}
              disabled={running}
              className="flex items-center gap-1.5 px-3.5 py-1.5 rounded bg-[#14B8A6] hover:bg-[#0D9488] disabled:opacity-50 text-[#0B0D10] text-[12px] font-semibold cursor-pointer"
            >
              <Play className="h-3.5 w-3.5" />
              {running ? "Running Suite..." : "Run Evaluation Suite"}
            </button>
          </div>
        </div>
      </div>

      {error && (
        <div className="rounded border border-[#EF4444]/40 bg-[#EF4444]/10 px-3 py-2 text-[12px] text-[#EF4444]">
          {error}
        </div>
      )}

      {!report || !adaptive || !baseline ? (
        <div className="rounded-md border border-[#232830] bg-[#111418] p-8 text-center text-[13px] text-[#9AA4B2]">
          Load a saved benchmark or click &ldquo;Run Evaluation Suite&rdquo; to inspect comparison metrics.
        </div>
      ) : (
        <>
          {/* Summary KPI Strip with Prominent Percentage Deltas */}
          <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
            <KpiCard
              label="Latency Reduction"
              value={pctReduction(adaptive.avg_latency_ms, baseline.avg_latency_ms)}
              sub={`Avg: ${adaptive.avg_latency_ms.toFixed(1)} vs ${baseline.avg_latency_ms.toFixed(1)} ms`}
              accent
            />
            <KpiCard
              label="Cost Reduction"
              value={pctReduction(adaptive.total_cost_usd, baseline.total_cost_usd)}
              sub={`$${adaptive.total_cost_usd.toFixed(5)} vs $${baseline.total_cost_usd.toFixed(5)}`}
              accent
            />
            <KpiCard
              label="Token Reduction"
              value={pctReduction(adaptive.total_tokens, baseline.total_tokens)}
              sub={`${adaptive.total_tokens.toLocaleString()} vs ${baseline.total_tokens.toLocaleString()}`}
              accent
            />
            <KpiCard
              label="Model Call Reduction"
              value={pctReduction(adaptive.total_model_calls, baseline.total_model_calls)}
              sub={`${adaptive.total_model_calls} vs ${baseline.total_model_calls} calls`}
              accent
            />
            <KpiCard
              label="Correctness (A / B)"
              value={`${adaptive.correct_count}/${adaptive.total_queries}`}
              sub={`Baseline: ${baseline.correct_count}/${baseline.total_queries} (${(((baseline.correct_count / Math.max(1, baseline.total_queries)) * 100)).toFixed(0)}%)`}
            />
            <KpiCard
              label="Failure Rate (A / B)"
              value={`${((adaptive.failure_rate ?? 0) * 100).toFixed(1)}%`}
              sub={`Baseline: ${((baseline.failure_rate ?? 0) * 100).toFixed(1)}% | Esc: ${adaptive.total_escalations ?? 0}`}
            />
          </div>

          {/* Overall Comparison Chart (before per-query breakdown) */}
          <div className="rounded-md border border-[#232830] bg-[#111418] p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-[12px] uppercase tracking-wider font-medium text-[#9AA4B2]">
                Overall Resource Footprint (% of Fixed Baseline = 100%)
              </h3>
              <span className="font-mono text-[11px] text-[#636D7B]">
                Lower % indicates greater adaptive savings
              </span>
            </div>
            <div className="h-[200px]">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={overallComparisonData}>
                  <CartesianGrid stroke="#1C2129" strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="metric" stroke="#636D7B" tick={{ fontSize: 11, fontFamily: "JetBrains Mono" }} />
                  <YAxis unit="%" domain={[0, 110]} stroke="#636D7B" tick={{ fontSize: 11, fontFamily: "JetBrains Mono" }} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#111418",
                      border: "1px solid #232830",
                      borderRadius: "4px",
                      fontSize: "12px",
                      fontFamily: "JetBrains Mono",
                    }}
                    formatter={(val, name, props) => {
                      const row = props.payload;
                      const raw = name === "Adaptive (%)" ? row.adaptiveRaw : row.baselineRaw;
                      return [`${val}% (${raw})`, name];
                    }}
                  />
                  <Legend wrapperStyle={{ fontSize: "11px" }} />
                  <Bar dataKey="adaptivePct" name="Adaptive (%)" fill="#14B8A6" radius={[2, 2, 0, 0]} />
                  <Bar dataKey="baselinePct" name="Fixed Baseline (100%)" fill="#64748B" radius={[2, 2, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Per-Query Charts */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div className="rounded-md border border-[#232830] bg-[#111418] p-4 space-y-3">
              <h3 className="text-[12px] uppercase tracking-wider font-medium text-[#9AA4B2]">
                Estimated Cost per Query (micro-USD)
              </h3>
              <div className="h-[230px]">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData} margin={{ top: 8, right: 20, left: 0, bottom: 0 }}>
                    <CartesianGrid stroke="#1C2129" strokeDasharray="3 3" vertical={false} />
                    <XAxis
                      dataKey="id"
                      interval={2}
                      stroke="#636D7B"
                      tick={{ fontSize: 10, fontFamily: "JetBrains Mono" }}
                    />
                    <YAxis stroke="#636D7B" tick={{ fontSize: 11, fontFamily: "JetBrains Mono" }} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#111418",
                        border: "1px solid #232830",
                        borderRadius: "4px",
                        fontSize: "12px",
                        fontFamily: "JetBrains Mono",
                      }}
                    />
                    <Legend wrapperStyle={{ fontSize: "11px" }} />
                    <Bar dataKey="adaptiveCostMicro" name="Adaptive (uUSD)" fill="#14B8A6" radius={[2, 2, 0, 0]} />
                    <Bar dataKey="baselineCostMicro" name="Baseline (uUSD)" fill="#64748B" radius={[2, 2, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="rounded-md border border-[#232830] bg-[#111418] p-4 space-y-3">
              <h3 className="text-[12px] uppercase tracking-wider font-medium text-[#9AA4B2]">
                Model Calls per Query
              </h3>
              <div className="h-[230px]">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData} margin={{ top: 8, right: 20, left: 0, bottom: 0 }}>
                    <CartesianGrid stroke="#1C2129" strokeDasharray="3 3" vertical={false} />
                    <XAxis
                      dataKey="id"
                      interval={2}
                      stroke="#636D7B"
                      tick={{ fontSize: 10, fontFamily: "JetBrains Mono" }}
                    />
                    <YAxis allowDecimals={false} stroke="#636D7B" tick={{ fontSize: 11, fontFamily: "JetBrains Mono" }} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#111418",
                        border: "1px solid #232830",
                        borderRadius: "4px",
                        fontSize: "12px",
                        fontFamily: "JetBrains Mono",
                      }}
                    />
                    <Legend wrapperStyle={{ fontSize: "11px" }} />
                    <Bar dataKey="adaptiveCalls" name="Adaptive Calls" fill="#14B8A6" radius={[2, 2, 0, 0]} />
                    <Bar dataKey="baselineCalls" name="Baseline Calls" fill="#64748B" radius={[2, 2, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          {/* Detailed Table */}
          <div className="rounded-md border border-[#232830] bg-[#111418] overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-[#232830] text-[11px] uppercase tracking-wider text-[#636D7B] whitespace-nowrap">
                  <th className="py-2.5 px-3 font-medium">ID</th>
                  <th className="py-2.5 px-3 font-medium">Category</th>
                  <th className="py-2.5 px-3 font-medium">Adaptive Nodes</th>
                  <th className="py-2.5 px-3 font-medium">Calls (A/B)</th>
                  <th className="py-2.5 px-3 font-medium">Cost (A/B)</th>
                  <th className="py-2.5 px-3 font-medium">Correct (A/B)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#232830] text-[12px]">
                {report.items.map((row) => (
                  <tr key={row.id} className="hover:bg-[#161A20]">
                    <td className="py-2 px-3 font-mono text-[#14B8A6] whitespace-nowrap">{row.id}</td>
                    <td className="py-2 px-3 font-mono text-[#9AA4B2] whitespace-nowrap">{row.category}</td>
                    <td className="py-2 px-3 font-mono text-[11px] text-[#E6EAF0]">
                      {row.adaptive.executed_nodes.join(" -> ")}
                    </td>
                    <td className="py-2 px-3 font-mono text-[#E6EAF0] whitespace-nowrap">
                      {row.adaptive.model_calls} / {row.baseline.model_calls}
                    </td>
                    <td className="py-2 px-3 font-mono text-[#E6EAF0] whitespace-nowrap">
                      ${row.adaptive.estimated_cost_usd.toFixed(6)} / ${row.baseline.estimated_cost_usd.toFixed(6)}
                    </td>
                    <td className="py-2 px-3 font-mono whitespace-nowrap">
                      <span className={row.adaptive.correct ? "text-[#22C55E]" : "text-[#EF4444]"}>
                        {row.adaptive.correct ? "PASS" : "FAIL"}
                      </span>
                      {" / "}
                      <span className={row.baseline.correct ? "text-[#22C55E]" : "text-[#EF4444]"}>
                        {row.baseline.correct ? "PASS" : "FAIL"}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}

function KpiCard({
  label,
  value,
  sub,
  accent,
}: {
  label: string;
  value: string;
  sub: string;
  accent?: boolean;
}) {
  return (
    <div className="rounded-md border border-[#232830] bg-[#111418] p-3">
      <div className="text-[10px] uppercase tracking-wider text-[#9AA4B2] font-medium">{label}</div>
      <div
        className={`mt-1 font-mono text-[17px] font-semibold ${
          accent ? "text-[#14B8A6]" : "text-[#E6EAF0]"
        }`}
      >
        {value}
      </div>
      <div className="mt-0.5 font-mono text-[11px] text-[#9AA4B2]">{sub}</div>
    </div>
  );
}
