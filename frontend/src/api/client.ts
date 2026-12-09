import type { components } from "./schema";

type Schemas = components["schemas"];
export type Incident = Schemas["Incident-Output"];
export type IncidentInput = Schemas["Incident-Input"];
export type Decision = Schemas["Decision"];
export type DecisionSummary = Schemas["DecisionSummary"];
export type DecisionOutcome = Schemas["DecisionOutcome"];
export type EvidenceItem = Schemas["EvidenceItem"];
export type EvalCase = Schemas["EvalCase"];
export type EvalReport = Schemas["EvalReport"];
export type EvalSummary = Schemas["EvalSummary"];
export type CaseRecord = Schemas["CaseRecord"];
export type HealthStatus = Schemas["HealthStatus"];

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

export interface Traced<T> {
  data: T;
  traceId: string | null;
}

async function request<T>(path: string, init?: RequestInit): Promise<Traced<T>> {
  const response = await fetch(`/api${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...init?.headers },
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail = body?.detail;
    const message =
      typeof detail === "string"
        ? detail
        : Array.isArray(detail)
          ? detail.map((d: { loc: unknown[]; msg: string }) => `${d.loc.join(".")}: ${d.msg}`).join("; ")
          : response.statusText;
    throw new ApiError(response.status, message);
  }
  return { data: (await response.json()) as T, traceId: response.headers.get("X-Trace-Id") };
}

export const api = {
  health: () => request<HealthStatus>("/health"),
  examples: () => request<EvalCase[]>("/examples"),
  analyze: (incident: IncidentInput) =>
    request<Decision>("/incidents/analyze", { method: "POST", body: JSON.stringify(incident) }),
  decisions: (limit = 50) => request<DecisionSummary[]>(`/incidents?limit=${limit}`),
  decision: (id: string) => request<Decision>(`/incidents/${encodeURIComponent(id)}`),
  latestEval: (split: "dev" | "test") => request<EvalReport>(`/eval/latest?split=${split}`),
};

export const signozUrl = import.meta.env.VITE_SIGNOZ_URL ?? "http://localhost:8085";
export const traceUrl = (traceId: string) => `${signozUrl}/trace/${traceId}`;
