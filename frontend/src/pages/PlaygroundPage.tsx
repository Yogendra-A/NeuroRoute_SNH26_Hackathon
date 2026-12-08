import { useRef, useState } from "react";
import { AlertTriangle, CheckCircle2, ImagePlus, Play, RotateCcw, ShieldAlert, X } from "lucide-react";
import { fetchDemoVisionSampleBase64, streamInference } from "../api";
import { ExecutionGraphView } from "../components/ExecutionGraphView";
import { MarkdownRenderer } from "../components/MarkdownRenderer";
import type { ExecutionGraph, ExecutionResult, NodeTrace, QueryAnalysis } from "../types";

const PRESET_QUERIES: {
  label: string;
  query: string;
  confidenceThreshold?: number;
  loadSampleImage?: boolean;
}[] = [
  { label: "Simple", query: "What is the capital of France?" },
  { label: "Calculator", query: "Calculate (1250 * 0.18) + 45" },
  { label: "Retrieval", query: "What is the NeuroRoute specification for FAISS?" },
  {
    label: "Parallel",
    query: "Explain how NeuroRoute tiered routing reduces cost and calculate 800 * 0.25",
  },
  {
    label: "Escalation",
    query: "Summarize NeuroRoute's fallback behavior when a component times out.",
    confidenceThreshold: 0.99,
  },
  {
    label: "Vision",
    query:
      "Inspect the attached NeuroRoute architecture diagram and summarize the three inference tiers and their target latencies.",
    loadSampleImage: true,
  },
];

export function PlaygroundPage() {
  const [query, setQuery] = useState(PRESET_QUERIES[3].query);
  const [mode, setMode] = useState<"adaptive" | "baseline">("adaptive");
  const [maxCalls, setMaxCalls] = useState(4);
  const [maxTokens, setMaxTokens] = useState(4096);
  const [confidenceThreshold, setConfidenceThreshold] = useState(0.65);
  const [imageAttachment, setImageAttachment] = useState<{
    base64: string;
    mimeType: "image/png" | "image/jpeg" | "image/webp";
    filename: string;
    sizeBytes: number;
  } | null>(null);

  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [analysis, setAnalysis] = useState<QueryAnalysis | null>(null);
  const [graph, setGraph] = useState<ExecutionGraph | null>(null);
  const [traces, setTraces] = useState<NodeTrace[]>([]);
  const [activeNodes, setActiveNodes] = useState<string[]>([]);
  const [eventsLog, setEventsLog] = useState<string[]>([]);
  const [result, setResult] = useState<ExecutionResult | null>(null);

  const abortRef = useRef<AbortController | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  function handleImageSelected(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    const allowed = ["image/png", "image/jpeg", "image/webp"] as const;
    if (!allowed.includes(file.type as (typeof allowed)[number])) {
      setError(`Unsupported image type '${file.type}'. Use PNG, JPEG, or WEBP.`);
      return;
    }
    if (file.size > 4 * 1024 * 1024) {
      setError("Image file exceeds 4 MB limit.");
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      const dataUrl = String(reader.result || "");
      const b64 = dataUrl.includes(",") ? dataUrl.split(",", 2)[1] : dataUrl;
      setError(null);
      setImageAttachment({
        base64: b64,
        mimeType: file.type as "image/png" | "image/jpeg" | "image/webp",
        filename: file.name,
        sizeBytes: file.size,
      });
    };
    reader.readAsDataURL(file);
  }

  async function handleRun() {
    if (!query.trim() || running) return;
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setRunning(true);
    setError(null);
    setAnalysis(null);
    setGraph(null);
    setTraces([]);
    setActiveNodes([]);
    setResult(null);
    setEventsLog([`[${new Date().toLocaleTimeString()}] Starting ${mode} execution stream...`]);

    try {
      await streamInference(
        {
          query: query.trim(),
          mode,
          max_model_calls: mode === "adaptive" ? maxCalls : undefined,
          max_tokens: mode === "adaptive" ? maxTokens : undefined,
          confidence_threshold: mode === "adaptive" ? confidenceThreshold : undefined,
          persist: true,
          image_base64: mode === "adaptive" && imageAttachment ? imageAttachment.base64 : undefined,
          image_mime_type: mode === "adaptive" && imageAttachment ? imageAttachment.mimeType : undefined,
          image_filename: mode === "adaptive" && imageAttachment ? imageAttachment.filename : undefined,
        },
        (ev) => {
          if (ev.type === "graph_built") {
            setAnalysis(ev.analysis);
            setGraph(ev.graph);
            setEventsLog((prev) => [
              ...prev,
              `[graph_built] ${ev.graph.nodes.length} nodes, entry=${ev.graph.entry_node}`,
            ]);
          } else if (ev.type === "node_started") {
            setActiveNodes((prev) => [...new Set([...prev, ev.node_id])]);
            setEventsLog((prev) => [
              ...prev,
              `[node_started] ${ev.node_id} (${ev.node_type})${ev.parallel ? " [parallel]" : ""}`,
            ]);
          } else if (ev.type === "node_completed") {
            setActiveNodes((prev) => prev.filter((id) => id !== ev.trace.node_id));
            setTraces((prev) => [...prev, ev.trace]);
            setEventsLog((prev) => [
              ...prev,
              `[node_completed] ${ev.trace.node_id} -> ${ev.trace.status} (${ev.trace.duration_ms.toFixed(1)}ms)`,
            ]);
          } else if (ev.type === "escalation") {
            setEventsLog((prev) => [
              ...prev,
              `[escalation] ${ev.event.from_node} -> ${ev.event.to_node} (score=${ev.event.before_confidence})`,
            ]);
          } else if (ev.type === "completed") {
            setResult(ev.result);
            setActiveNodes([]);
            setEventsLog((prev) => [
              ...prev,
              `[completed] run_id=${ev.result.run_id} status=${ev.result.status}`,
            ]);
          } else if (ev.type === "error") {
            setError(ev.error);
          }
        },
        controller.signal,
      );
    } catch (err) {
      if ((err as Error).name !== "AbortError") {
        setError((err as Error).message);
      }
    } finally {
      setRunning(false);
    }
  }

  const activeGraph = result?.graph ?? graph;
  const activeAnalysis = result?.analysis ?? analysis;
  const activeTraces = result?.node_traces ?? traces;

  return (
    <div className="space-y-4 max-w-[1440px]">
      {/* Query & Budget Control Panel */}
      <section className="rounded-md border border-[#232830] bg-[#111418] p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#232830] pb-2.5">
          <div className="text-[12px] text-[#9AA4B2]">
            Dynamically constructs a per-query inference DAG across models, FAISS retrieval, AST tools, and vision.
          </div>
          <span className="font-mono text-[10px] uppercase text-[#636D7B]">
            SNH-AI-02 Control Plane
          </span>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-[11px] uppercase tracking-wider text-[#636D7B] font-medium mr-1">
              Presets:
            </span>
            {PRESET_QUERIES.map((p) => (
              <button
                key={p.label}
                type="button"
                onClick={async () => {
                  setQuery(p.query);
                  setConfidenceThreshold(p.confidenceThreshold ?? 0.65);
                  if (p.loadSampleImage) {
                    try {
                      setMode("adaptive");
                      const sample = await fetchDemoVisionSampleBase64();
                      setImageAttachment(sample);
                      setError(null);
                    } catch (err) {
                      setError((err as Error).message);
                    }
                  } else {
                    setImageAttachment(null);
                    if (fileInputRef.current) fileInputRef.current.value = "";
                  }
                }}
                className="px-2 py-1 rounded border border-[#232830] bg-[#161A20] hover:border-[#303742] text-[11px] text-[#9AA4B2] hover:text-[#E6EAF0] transition-colors cursor-pointer"
              >
                {p.label}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-1 rounded border border-[#232830] bg-[#0B0D10] p-0.5">
            {(["adaptive", "baseline"] as const).map((m) => (
              <button
                key={m}
                type="button"
                onClick={() => setMode(m)}
                className={`px-2.5 py-1 rounded text-[12px] font-medium capitalize transition-colors cursor-pointer ${
                  mode === m
                    ? "bg-[#1C2129] text-[#14B8A6] border border-[#303742]"
                    : "text-[#9AA4B2] hover:text-[#E6EAF0] border border-transparent"
                }`}
              >
                {m === "baseline" ? "Fixed Baseline" : "Adaptive Graph"}
              </button>
            ))}
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-3">
          <div className="lg:col-span-8">
            <label htmlFor="query-input" className="sr-only">
              Inference Query
            </label>
            <textarea
              id="query-input"
              rows={2}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Enter a query to analyze, route, and execute..."
              className="w-full rounded border border-[#232830] bg-[#0B0D10] px-3 py-2 text-[13px] text-[#E6EAF0] placeholder-[#636D7B] focus:outline-none focus:border-[#14B8A6]"
            />
          </div>

          <div className="lg:col-span-4 grid grid-cols-3 gap-2 items-end">
            <div>
              <label className="block text-[10px] uppercase tracking-wider text-[#636D7B] mb-1">
                Max Calls
              </label>
              <input
                type="number"
                min={1}
                max={10}
                disabled={mode === "baseline"}
                value={maxCalls}
                onChange={(e) => setMaxCalls(Number(e.target.value))}
                className="w-full rounded border border-[#232830] bg-[#0B0D10] px-2 py-1.5 font-mono text-[12px] text-[#E6EAF0] disabled:opacity-45"
              />
            </div>
            <div>
              <label className="block text-[10px] uppercase tracking-wider text-[#636D7B] mb-1">
                Token Cap
              </label>
              <input
                type="number"
                min={256}
                step={256}
                disabled={mode === "baseline"}
                value={maxTokens}
                onChange={(e) => setMaxTokens(Number(e.target.value))}
                className="w-full rounded border border-[#232830] bg-[#0B0D10] px-2 py-1.5 font-mono text-[12px] text-[#E6EAF0] disabled:opacity-45"
              />
            </div>
            <div>
              <label className="block text-[10px] uppercase tracking-wider text-[#636D7B] mb-1">
                Conf. Gate
              </label>
              <input
                type="number"
                min={0.1}
                max={0.99}
                step={0.05}
                disabled={mode === "baseline"}
                value={confidenceThreshold}
                onChange={(e) => setConfidenceThreshold(Number(e.target.value))}
                className="w-full rounded border border-[#232830] bg-[#0B0D10] px-2 py-1.5 font-mono text-[12px] text-[#E6EAF0] disabled:opacity-45"
              />
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
          <div className="flex flex-wrap items-center gap-2">
            <input
              ref={fileInputRef}
              type="file"
              accept="image/png,image/jpeg,image/webp"
              onChange={handleImageSelected}
              className="hidden"
            />
            <button
              type="button"
              disabled={mode === "baseline"}
              onClick={() => fileInputRef.current?.click()}
              className="flex items-center gap-1.5 px-2.5 py-1 rounded border border-[#232830] bg-[#161A20] hover:border-[#303742] disabled:opacity-45 text-[11px] text-[#9AA4B2] hover:text-[#E6EAF0] cursor-pointer"
            >
              <ImagePlus className="h-3.5 w-3.5 text-[#14B8A6]" />
              Attach Image
            </button>
            {imageAttachment && (
              <span className="inline-flex items-center gap-1.5 px-2 py-1 rounded border border-[#14B8A6]/40 bg-[#14B8A6]/10 font-mono text-[11px] text-[#14B8A6]">
                {imageAttachment.filename} ({Math.max(1, Math.round(imageAttachment.sizeBytes / 1024))} KB)
                <button
                  type="button"
                  onClick={() => {
                    setImageAttachment(null);
                    if (fileInputRef.current) fileInputRef.current.value = "";
                  }}
                  aria-label="Remove attached image"
                  className="hover:text-[#E6EAF0] cursor-pointer"
                >
                  <X className="h-3 w-3" />
                </button>
              </span>
            )}
            <span className="font-mono text-[11px] text-[#636D7B]">
              {mode === "baseline"
                ? "Fixed baseline ignores adaptive budgets & vision."
                : "Adaptive mode dynamically selects nodes and enforces configured budgets."}
            </span>
          </div>
          <div className="flex items-center gap-2">
            {result && (
              <button
                type="button"
                onClick={() => {
                  setResult(null);
                  setGraph(null);
                  setTraces([]);
                  setEventsLog([]);
                  setAnalysis(null);
                }}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded border border-[#232830] bg-[#161A20] hover:border-[#303742] text-[12px] text-[#9AA4B2] cursor-pointer"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                Clear
              </button>
            )}
            <button
              type="button"
              onClick={handleRun}
              disabled={running || !query.trim()}
              className="flex items-center gap-1.5 px-3.5 py-1.5 rounded bg-[#14B8A6] hover:bg-[#0D9488] disabled:opacity-50 text-[#0B0D10] text-[12px] font-semibold transition-colors cursor-pointer"
            >
              <Play className="h-3.5 w-3.5" />
              {running ? "Executing..." : "Run Inference"}
            </button>
          </div>
        </div>
      </section>

      {error && (
        <div className="rounded-md border border-[#EF4444]/40 bg-[#EF4444]/10 px-4 py-2.5 text-[13px] text-[#EF4444] flex items-center gap-2">
          <AlertTriangle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Main Split: Execution Graph + Metrics & Output */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        <div className="xl:col-span-7 space-y-3">
          <div className="rounded-md border border-[#232830] bg-[#111418] p-3 space-y-2.5">
            <div className="flex items-center justify-between">
              <h2 className="text-[12px] uppercase tracking-wider font-medium text-[#9AA4B2]">
                Runtime Execution Graph
              </h2>
              {activeGraph && (
                <span className="font-mono text-[11px] text-[#636D7B]">{activeGraph.graph_id}</span>
              )}
            </div>
            <ExecutionGraphView
              graph={activeGraph}
              traces={activeTraces}
              activeNodeIds={activeNodes}
              executedNodeIds={result?.executed_nodes ?? []}
              skippedNodeIds={result?.skipped_nodes ?? []}
              heightClass="h-[370px]"
            />
            {activeGraph && (
              <div className="rounded border border-[#232830] bg-[#0B0D10] px-3 py-2 text-[12px] text-[#9AA4B2]">
                <span className="font-mono text-[11px] text-[#14B8A6] mr-2">ROUTING:</span>
                {activeGraph.routing_explanation}
              </div>
            )}
          </div>

          {/* Live Stream Event Log */}
          <div className="rounded-md border border-[#232830] bg-[#111418] p-3 space-y-2">
            <h2 className="text-[12px] uppercase tracking-wider font-medium text-[#9AA4B2]">
              Execution Event Stream
            </h2>
            <div className="h-[115px] overflow-y-auto rounded border border-[#232830] bg-[#0B0D10] p-2.5 font-mono text-[11px] text-[#9AA4B2] space-y-1">
              {eventsLog.length === 0 ? (
                <span className="text-[#636D7B]">No events yet.</span>
              ) : (
                eventsLog.map((line, i) => <div key={i}>{line}</div>)
              )}
            </div>
          </div>
        </div>

        {/* Right Column: Metrics, Response, Citations, Analysis */}
        <div className="xl:col-span-5 space-y-3">
          {/* Measured Telemetry Strip */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
            <MetricCell
              label="Latency"
              value={result ? `${result.total_latency_ms.toFixed(1)} ms` : "—"}
            />
            <MetricCell label="Calls" value={result ? String(result.model_calls) : "—"} />
            <MetricCell
              label="Tokens"
              value={result ? `${result.input_tokens + result.output_tokens}` : "—"}
              sub={result ? `${result.input_tokens}/${result.output_tokens}` : undefined}
            />
            <MetricCell
              label="Est. Cost"
              value={result ? `$${result.estimated_cost_usd.toFixed(6)}` : "—"}
            />
          </div>

          {/* Final Response */}
          <div className="rounded-md border border-[#232830] bg-[#111418] p-3.5 space-y-2.5">
            <div className="flex items-center justify-between">
              <h2 className="text-[12px] uppercase tracking-wider font-medium text-[#9AA4B2]">
                Response & Citations
              </h2>
              {result && (
                <span
                  className={`font-mono text-[10px] uppercase px-1.5 py-0.5 rounded border ${
                    result.status === "failed"
                      ? "border-[#EF4444]/40 text-[#EF4444]"
                      : result.status === "escalated"
                        ? "border-[#F59E0B]/40 text-[#F59E0B]"
                        : "border-[#22C55E]/40 text-[#22C55E]"
                  }`}
                >
                  {result.status}
                </span>
              )}
            </div>
            <div className="rounded border border-[#232830] bg-[#0B0D10] p-3 min-h-[110px] max-h-[320px] overflow-y-auto">
              {result ? (
                <MarkdownRenderer content={result.final_answer} />
              ) : (
                <span className="text-[13px] text-[#636D7B]">Awaiting execution.</span>
              )}
            </div>

            {result && result.citations.length > 0 && (
              <div className="space-y-1">
                <div className="text-[11px] uppercase tracking-wider text-[#636D7B] font-medium">
                  Citations
                </div>
                <ul className="space-y-1">
                  {result.citations.map((c, idx) => (
                    <li
                      key={idx}
                      className="font-mono text-[11px] text-[#9AA4B2] bg-[#161A20] border border-[#232830] rounded px-2 py-1"
                    >
                      {c}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>

          {/* Heuristic Confidence & Query Analysis */}
          <div className="rounded-md border border-[#232830] bg-[#111418] p-3.5 space-y-2.5">
            <div className="flex items-center justify-between">
              <h2 className="text-[12px] uppercase tracking-wider font-medium text-[#9AA4B2]">
                Confidence & Classification
              </h2>
              {result?.confidence && (
                <span className="font-mono text-[10px] text-[#636D7B] border border-[#232830] px-1.5 py-0.5 rounded">
                  HEURISTIC (NOT CALIBRATED)
                </span>
              )}
            </div>

            {result?.confidence ? (
              <div className="space-y-2">
                <div className="flex items-center justify-between text-[12px]">
                  <span className="text-[#9AA4B2] flex items-center gap-1.5">
                    {result.confidence.should_escalate ? (
                      <ShieldAlert className="h-3.5 w-3.5 text-[#F59E0B]" />
                    ) : (
                      <CheckCircle2 className="h-3.5 w-3.5 text-[#22C55E]" />
                    )}
                    {result.confidence.reason}
                  </span>
                  <span className="font-mono text-[13px] font-semibold text-[#E6EAF0]">
                    {result.confidence.score.toFixed(3)}
                  </span>
                </div>
                <div className="grid grid-cols-1 gap-1">
                  {result.confidence.signals.map((sig) => (
                    <div
                      key={sig.name}
                      className="flex items-center justify-between text-[11px] bg-[#0B0D10] border border-[#232830] rounded px-2 py-1"
                    >
                      <span className="font-mono text-[#9AA4B2]">{sig.name}</span>
                      <span className="font-mono text-[#E6EAF0]">
                        {sig.value.toFixed(2)} <span className="text-[#636D7B]">(w={sig.weight})</span>
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            ) : activeAnalysis ? (
              <div className="text-[12px] text-[#9AA4B2]">{activeAnalysis.explanation}</div>
            ) : (
              <div className="text-[12px] text-[#636D7B]">No classification data yet.</div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

function MetricCell({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="rounded-md border border-[#232830] bg-[#111418] px-2.5 py-2 min-w-0">
      <div className="text-[10px] uppercase tracking-wider text-[#636D7B] font-medium whitespace-nowrap">
        {label}
      </div>
      <div className="mt-0.5 font-mono text-[13px] font-semibold text-[#E6EAF0] whitespace-nowrap">
        {value}
      </div>
      {sub && <div className="font-mono text-[10px] text-[#636D7B] whitespace-nowrap">{sub}</div>}
    </div>
  );
}
