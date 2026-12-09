import type { DecisionOutcome } from "@/api/client";

const OUTCOME_LABELS: Record<DecisionOutcome, string> = {
  confirm_original_decision: "Confirm on-field decision",
  overturn_award_goal: "Overturn: award goal",
  overturn_disallow_goal: "Overturn: disallow goal",
  overturn_award_penalty: "Overturn: award penalty",
  overturn_cancel_penalty: "Overturn: cancel penalty",
  overturn_upgrade_to_red: "Overturn: upgrade to red",
  overturn_downgrade_card: "Overturn: downgrade card",
  overturn_correct_identity: "Overturn: correct identity",
  no_further_action: "No further action",
  inconclusive: "Inconclusive",
};

export type OutcomeKind = "overturn" | "confirm" | "neutral";

export function outcomeLabel(outcome: string | null | undefined): string {
  if (!outcome) return "—";
  return OUTCOME_LABELS[outcome as DecisionOutcome] ?? humanize(outcome);
}

export function outcomeKind(outcome: string | null | undefined): OutcomeKind {
  if (outcome?.startsWith("overturn_")) return "overturn";
  if (outcome === "confirm_original_decision") return "confirm";
  return "neutral";
}

export function humanize(value: string): string {
  const text = value.replaceAll("_", " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export function pct(value: number | null | undefined, digits = 0): string {
  return value == null ? "—" : `${(value * 100).toFixed(digits)}%`;
}

export function num(value: number | null | undefined, digits = 2): string {
  return value == null ? "—" : value.toFixed(digits);
}

export function dateTime(iso: string): string {
  return new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

export function methodLabel(method: string): string {
  const [kind, name] = method.split("/", 2);
  if (kind === "baseline") return `${humanize(name ?? "")} (baseline)`;
  return name ?? method;
}

export function isAgent(method: string): boolean {
  return method.startsWith("agent/");
}
