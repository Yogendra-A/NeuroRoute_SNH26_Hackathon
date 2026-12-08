export type ComplexityLevel = "simple" | "moderate" | "complex";
export type RiskLevel = "low" | "medium" | "high";
export type ExecutionStatus = "success" | "failed" | "skipped" | "escalated" | "budget_exhausted";

export interface ComputationalBudget {
  max_model_calls: number;
  max_tokens: number;
  max_latency_ms: number;
  max_escalations: number;
}

export interface QueryAnalysis {
  complexity: ComplexityLevel;
  reasoning_required: boolean;
  retrieval_required: boolean;
  tool_required: boolean;
  multimodal_required: boolean;
  risk_level: RiskLevel;
  budget: ComputationalBudget;
  explanation: string;
  signals: Record<string, unknown>;
}

export interface GraphNode {
  node_id: string;
  node_type: string;
  label: string;
  config: Record<string, unknown>;
}

export interface GraphEdge {
  source: string;
  target: string;
  condition: string;
}

export interface ExecutionGraph {
  graph_id: string;
  entry_node: string;
  nodes: GraphNode[];
  edges: GraphEdge[];
  routing_explanation: string;
}

export interface NodeTrace {
  node_id: string;
  node_type: string;
  status: ExecutionStatus;
  started_at: string;
  duration_ms: number;
  input_summary: string;
  output_summary: string;
  error: string | null;
  metadata: Record<string, unknown>;
}

export interface EscalationEvent {
  from_node: string;
  to_node: string;
  reason: string;
  before_confidence: number;
  after_confidence: number | null;
}

export interface ConfidenceSignal {
  name: string;
  value: number;
  weight: number;
  detail: string;
}

export interface ConfidenceEstimate {
  score: number;
  is_calibrated: boolean;
  should_escalate: boolean;
  reason: string;
  signals: ConfidenceSignal[];
}

export interface VerificationResult {
  status: string;
  issues: string[];
  explanation: string;
  model_used: string | null;
}

export interface ExecutionResult {
  run_id: string;
  created_at: string;
  query: string;
  mode: "adaptive" | "baseline";
  provider?: string;
  data_mode?: "live" | "simulated";
  modality?: "text" | "image";
  image_metadata?: { filename?: string; mime_type?: string; size_bytes?: number } | null;
  analysis: QueryAnalysis | null;
  graph: ExecutionGraph;
  node_traces: NodeTrace[];
  escalations: EscalationEvent[];
  final_answer: string;
  confidence: ConfidenceEstimate | null;
  verification: VerificationResult | null;
  citations: string[];
  total_latency_ms: number;
  model_calls: number;
  input_tokens: number;
  output_tokens: number;
  estimated_cost_usd: number;
  executed_nodes: string[];
  skipped_nodes: string[];
  failures: string[];
  status: ExecutionStatus;
}

export interface RunSummary {
  run_id: string;
  created_at: string;
  query: string;
  mode: "adaptive" | "baseline";
  provider?: string;
  data_mode?: "live" | "simulated";
  modality?: "text" | "image";
  image_metadata?: { filename?: string; mime_type?: string; size_bytes?: number } | null;
  status: ExecutionStatus;
  complexity: ComplexityLevel | null;
  risk_level: RiskLevel | null;
  model_calls: number;
  input_tokens: number;
  output_tokens: number;
  total_latency_ms: number;
  estimated_cost_usd: number;
  confidence_score: number | null;
  escalation_count: number;
  failure_count: number;
  executed_nodes: string[];
  skipped_nodes: string[];
}

export interface BenchmarkModeStats {
  total_queries: number;
  correct_count: number;
  correctness_rate?: number;
  failure_count?: number;
  failure_rate?: number;
  avg_latency_ms: number;
  median_latency_ms?: number;
  p95_latency_ms?: number;
  total_model_calls: number;
  total_input_tokens?: number;
  total_output_tokens?: number;
  total_tokens: number;
  total_cost_usd: number;
  total_escalations?: number;
  escalation_rate?: number;
  total_skipped_nodes?: number;
  avg_skipped_nodes?: number;
}

export interface BenchmarkItem {
  id: string;
  category: string;
  query: string;
  adaptive: {
    status: string;
    latency_ms: number;
    model_calls: number;
    input_tokens: number;
    output_tokens: number;
    estimated_cost_usd: number;
    executed_nodes: string[];
    skipped_nodes: string[];
    escalations: number;
    correct: boolean;
  };
  baseline: {
    status: string;
    latency_ms: number;
    model_calls: number;
    input_tokens: number;
    output_tokens: number;
    estimated_cost_usd: number;
    executed_nodes: string[];
    skipped_nodes: string[];
    escalations: number;
    correct: boolean;
  };
}

export interface BenchmarkReport {
  timestamp?: string;
  provider: string;
  data_mode: "simulated" | "live";
  lightweight_model?: string;
  advanced_model?: string;
  dataset?: string;
  items: BenchmarkItem[];
  summary: {
    adaptive: BenchmarkModeStats;
    baseline: BenchmarkModeStats;
  };
}

export interface SavedBenchmarkMeta {
  filename: string;
  is_canonical: boolean;
  timestamp: string;
  provider: string;
  data_mode: "simulated" | "live";
  dataset: string;
  total_queries: number;
}

export interface RuntimeSettings {
  provider: "mock" | "groq" | "gemini";
  fallback_provider?: "groq" | "gemini" | null;
  data_mode: "simulated" | "live";
  lightweight_model: string;
  advanced_model: string;
  vision_model?: string;
  resolved_lightweight_model: string;
  resolved_advanced_model: string;
  resolved_vision_model?: string;
  default_max_model_calls: number;
  default_token_budget: number;
  default_max_latency_ms: number;
  default_max_escalations: number;
  confidence_threshold: number;
  request_timeout_s: number;
  max_retries: number;
  provider_status: Record<string, { available: boolean; detail: string }>;
}

export type StreamEvent =
  | { type: "graph_built"; analysis: QueryAnalysis; graph: ExecutionGraph }
  | { type: "node_started"; node_id: string; node_type: string; parallel?: boolean }
  | { type: "node_completed"; trace: NodeTrace }
  | { type: "escalation"; event: EscalationEvent }
  | { type: "completed"; result: ExecutionResult }
  | { type: "error"; error: string };
