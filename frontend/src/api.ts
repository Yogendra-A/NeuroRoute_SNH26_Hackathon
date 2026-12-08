import type {
  BenchmarkReport,
  ExecutionResult,
  RunSummary,
  RuntimeSettings,
  SavedBenchmarkMeta,
  StreamEvent,
} from "./types";

const BASE = "";

export interface InferParams {
  query: string;
  mode: "adaptive" | "baseline";
  max_model_calls?: number;
  max_tokens?: number;
  confidence_threshold?: number;
  persist?: boolean;
  image_base64?: string;
  image_mime_type?: "image/png" | "image/jpeg" | "image/webp";
  image_filename?: string;
}

export async function streamInference(
  params: InferParams,
  onEvent: (event: StreamEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const res = await fetch(`${BASE}/api/infer/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(params),
    signal,
  });
  if (!res.ok || !res.body) {
    throw new Error(`Inference stream failed (${res.status})`);
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split("\n\n");
    buffer = parts.pop() ?? "";
    for (const part of parts) {
      const line = part.trim();
      if (!line.startsWith("data:")) continue;
      const jsonStr = line.slice(5).trim();
      if (!jsonStr) continue;
      onEvent(JSON.parse(jsonStr) as StreamEvent);
    }
  }
}

export async function fetchRuns(limit = 50, mode?: "adaptive" | "baseline"): Promise<RunSummary[]> {
  const qs = new URLSearchParams({ limit: String(limit) });
  if (mode) qs.set("mode", mode);
  const res = await fetch(`${BASE}/api/runs?${qs.toString()}`);
  if (!res.ok) throw new Error(`Failed to load runs (${res.status})`);
  const data = await res.json();
  return data.runs as RunSummary[];
}

export async function fetchRunDetail(runId: string): Promise<ExecutionResult> {
  const res = await fetch(`${BASE}/api/runs/${encodeURIComponent(runId)}`);
  if (!res.ok) throw new Error(`Failed to load run ${runId} (${res.status})`);
  return (await res.json()) as ExecutionResult;
}

export async function runBenchmarkApi(persist = false): Promise<BenchmarkReport> {
  const res = await fetch(`${BASE}/api/benchmark/run?persist=${persist}`, {
    method: "POST",
  });
  if (!res.ok) throw new Error(`Benchmark failed (${res.status})`);
  return (await res.json()) as BenchmarkReport;
}

export async function fetchSavedBenchmarks(): Promise<{
  canonical: string | null;
  runs: SavedBenchmarkMeta[];
}> {
  const res = await fetch(`${BASE}/api/benchmark/saved`);
  if (!res.ok) throw new Error(`Failed to list saved benchmarks (${res.status})`);
  return (await res.json()) as { canonical: string | null; runs: SavedBenchmarkMeta[] };
}

export async function loadSavedBenchmark(filename: string): Promise<BenchmarkReport> {
  const res = await fetch(`${BASE}/api/benchmark/saved/${encodeURIComponent(filename)}`);
  if (!res.ok) throw new Error(`Failed to load saved benchmark ${filename} (${res.status})`);
  return (await res.json()) as BenchmarkReport;
}

export async function fetchDemoVisionSampleBase64(): Promise<{
  base64: string;
  mimeType: "image/png";
  filename: string;
  sizeBytes: number;
}> {
  const res = await fetch(`${BASE}/api/demo/vision-sample`);
  if (!res.ok) throw new Error(`Failed to load demo vision sample (${res.status})`);
  const blob = await res.blob();
  const base64 = await new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const dataUrl = String(reader.result || "");
      resolve(dataUrl.includes(",") ? dataUrl.split(",", 2)[1] : dataUrl);
    };
    reader.onerror = () => reject(new Error("Failed to read demo image"));
    reader.readAsDataURL(blob);
  });
  return {
    base64,
    mimeType: "image/png",
    filename: "demo_vision_sample.png",
    sizeBytes: blob.size,
  };
}

export async function fetchSettings(): Promise<RuntimeSettings> {
  const res = await fetch(`${BASE}/api/settings`);
  if (!res.ok) throw new Error(`Failed to load settings (${res.status})`);
  return (await res.json()) as RuntimeSettings;
}

export async function updateSettings(
  patch: Partial<
    Pick<
      RuntimeSettings,
      | "provider"
      | "fallback_provider"
      | "lightweight_model"
      | "advanced_model"
      | "vision_model"
      | "default_max_model_calls"
      | "default_token_budget"
      | "confidence_threshold"
      | "request_timeout_s"
      | "max_retries"
    >
  >,
): Promise<RuntimeSettings> {
  const res = await fetch(`${BASE}/api/settings`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(patch),
  });
  if (!res.ok) throw new Error(`Failed to update settings (${res.status})`);
  return (await res.json()) as RuntimeSettings;
}
