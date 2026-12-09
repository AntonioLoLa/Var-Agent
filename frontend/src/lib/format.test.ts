import { describe, expect, it } from "vitest";

import { humanize, methodLabel, outcomeKind, outcomeLabel, pct } from "./format";

describe("format", () => {
  it("labels outcomes and classifies their direction", () => {
    expect(outcomeLabel("overturn_disallow_goal")).toBe("Overturn: disallow goal");
    expect(outcomeKind("overturn_disallow_goal")).toBe("overturn");
    expect(outcomeKind("confirm_original_decision")).toBe("confirm");
    expect(outcomeKind("inconclusive")).toBe("neutral");
    expect(outcomeLabel(null)).toBe("—");
  });

  it("formats rates and method names", () => {
    expect(pct(0.766)).toBe("77%");
    expect(pct(null)).toBe("—");
    expect(methodLabel("baseline/rule_only")).toBe("Rule only (baseline)");
    expect(methodLabel("agent/qwen2.5:7b")).toBe("qwen2.5:7b");
    expect(humanize("serious_foul_play")).toBe("Serious foul play");
  });
});
