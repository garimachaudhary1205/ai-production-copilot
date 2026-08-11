// ---- Auth ----
export type Role = "ENGINEER" | "ADMIN" | "VIEWER";

export interface LoginResponse {
  token: string;
  role: Role;
}

export interface Session {
  token: string;
  role: Role;
  username: string;
}

// ---- Incidents ----
export type Severity = "SEV1" | "SEV2" | "SEV3" | "HIGH" | "MEDIUM" | "LOW" | string;

export interface Incident {
  id: string;
  title: string;
  severity: Severity;
  service: string;
  status: string;
}

// ---- Investigation ----
export interface Evidence {
  source: string;
  ref: string;
  detail: string;
}

export interface RootCause {
  summary: string;
  confidence: number; // 0-100
  evidence: Evidence[];
  suggested_fix: string;
  patch: string; // unified diff
}

export interface ToolCall {
  tool: string;
  args: Record<string, unknown> | string;
  latency_ms: number;
  summary: string;
}

export interface Trace {
  total_latency_ms: number;
  llm_calls: number;
  tool_calls: number;
  input_tokens: number;
  output_tokens: number;
  cost_usd: number;
  patch_id: string;
  mode: string;
  model: string;
}

export interface InvestigationResult {
  question: string;
  root_cause: RootCause;
  timeline: string[];
  tool_calls: ToolCall[];
  trace: Trace;
}

// ---- Human-in-the-loop patch actions ----
export interface TestResults {
  passed: number;
  failed: number;
  duration_s: number;
  ok: boolean;
}

export interface RunTestsResponse {
  tests: TestResults;
  status: string;
}

export interface ApproveResponse {
  status: "approved";
  approved_by: string;
}

export interface CreatePrResponse {
  pr_url: string;
  status: "pr_created";
}
