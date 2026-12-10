import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";

import type { Decision } from "@/api/client";

import DecisionReport from "./DecisionReport.vue";

const decision: Decision = {
  decision_id: "decision_1",
  incident_id: "incident_1",
  outcome: "overturn_disallow_goal",
  confidence: 0.9,
  rationale: "Attacker beyond the second-last defender when the ball was played.",
  evidence_used: [
    {
      evidence_id: "ev_1",
      source: "deterministic_tool",
      status: "inferred",
      summary: "Offside margin +2.50",
      detail: null,
      law_reference: null,
    },
  ],
  law_references: [
    { law_id: "law11_offside_position", law_number: "Law 11", title: "Offside", snippet: "…", page: 109, score: 0.8 },
  ],
  fact_breakdown: { observed: [], inferred: ["Offside margin +2.50"], unknown: [] },
  critic_report: { passed: false, issues: [{ code: "uncited_law", message: "law99 was not provided", severity: "error" }], checked_claims: 1, checked_law_citations: 1 },
  revisions: 1,
  trace: [{ step: 1, node: "reason", summary: "draft", timestamp: "2026-12-09T20:00:00Z" }],
  created_at: "2026-12-09T20:00:00Z",
};

describe("DecisionReport", () => {
  it("shows the verdict, its grounding and the critic outcome", () => {
    const wrapper = mount(DecisionReport, {
      props: { decision, traceId: "a".repeat(32), expected: "confirm_original_decision" },
    });
    const text = wrapper.text();
    expect(wrapper.find(".kicker").text()).toBe("Overturn");
    expect(wrapper.find(".verdict-title").text()).toBe("Disallow goal");
    expect(text).toContain("Critic rejected");
    expect(text).toContain("1 revision");
    expect(text).toContain("Label says: Confirm on-field decision");
    expect(text).toContain("law11_offside_position");
    expect(text).toContain("page 109");
    expect(text).toContain("Uncited law");
    expect(wrapper.find("a[href$='/trace/" + "a".repeat(32) + "']").exists()).toBe(true);
  });
});
