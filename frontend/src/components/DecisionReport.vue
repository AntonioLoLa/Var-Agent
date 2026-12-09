<script setup lang="ts">
import { computed } from "vue";

import { traceUrl, type Decision, type DecisionOutcome, type EvidenceItem } from "@/api/client";
import StatusTag from "@/components/StatusTag.vue";
import { dateTime, humanize, outcomeKind, outcomeLabel, pct } from "@/lib/format";

const props = defineProps<{
  decision: Decision;
  traceId?: string | null;
  expected?: DecisionOutcome | null;
}>();

const kind = computed(() => outcomeKind(props.decision.outcome));
const matchesLabel = computed(() =>
  props.expected ? props.expected === props.decision.outcome : null,
);

const STATUS_ORDER = ["observed", "inferred", "unknown"] as const;
const STATUS_HINT = {
  observed: "from the incident input",
  inferred: "computed by a deterministic tool",
  unknown: "missing data",
} as const;

const evidenceByStatus = computed(() => {
  const groups = new Map<string, EvidenceItem[]>();
  for (const item of props.decision.evidence_used) {
    groups.set(item.status, [...(groups.get(item.status) ?? []), item]);
  }
  return STATUS_ORDER.filter((s) => groups.has(s)).map((s) => ({ status: s, items: groups.get(s)! }));
});

const facts = computed(() => {
  const b = props.decision.fact_breakdown;
  return [
    { status: "observed", items: b.observed },
    { status: "inferred", items: b.inferred },
    { status: "unknown", items: b.unknown },
  ].filter((g) => g.items.length > 0);
});
</script>

<template>
  <section class="report">
    <div :class="['verdict', kind]">
      <div class="verdict-main">
        <span class="eyebrow">VAR recommendation</span>
        <strong class="outcome">{{ outcomeLabel(decision.outcome) }}</strong>
        <div class="verdict-tags">
          <StatusTag
            :tone="decision.critic_report.passed ? 'good' : 'critical'"
            :label="decision.critic_report.passed ? 'Critic passed' : 'Critic rejected'"
          />
          <StatusTag
            v-if="decision.revisions > 0"
            tone="warning"
            :label="`${decision.revisions} revision${decision.revisions > 1 ? 's' : ''}`"
          />
          <StatusTag
            v-if="matchesLabel !== null"
            :tone="matchesLabel ? 'good' : 'critical'"
            :label="matchesLabel ? 'Matches the label' : `Label: ${outcomeLabel(expected)}`"
          />
        </div>
      </div>
      <div class="confidence" :aria-label="`Confidence ${pct(decision.confidence)}`">
        <span class="eyebrow">Confidence</span>
        <strong>{{ pct(decision.confidence) }}</strong>
        <div class="meter"><span :style="{ width: pct(decision.confidence, 1) }" /></div>
      </div>
    </div>

    <p class="rationale">{{ decision.rationale }}</p>
    <p class="meta">
      {{ decision.decision_id }} · {{ dateTime(decision.created_at) }}
      <template v-if="traceId">
        · <a :href="traceUrl(traceId)" target="_blank" rel="noopener">trace {{ traceId.slice(0, 8) }}… ↗</a>
      </template>
    </p>

    <div class="grid-2">
      <article class="card">
        <h3>Evidence</h3>
        <div v-for="group in evidenceByStatus" :key="group.status" class="evidence-group">
          <h4>
            <span :class="['fact-chip', group.status]">{{ group.status }}</span>
            <small>{{ STATUS_HINT[group.status] }}</small>
          </h4>
          <ul class="evidence">
            <li v-for="item in group.items" :key="item.evidence_id">
              <code>{{ item.evidence_id }}</code>
              <span>{{ item.summary }}</span>
              <small v-if="item.detail">{{ item.detail }}</small>
            </li>
          </ul>
        </div>
        <details v-if="facts.length" class="facts">
          <summary>Fact breakdown the decision relies on</summary>
          <div v-for="g in facts" :key="g.status">
            <span :class="['fact-chip', g.status]">{{ g.status }}</span>
            <ul>
              <li v-for="(f, i) in g.items" :key="i">{{ f }}</li>
            </ul>
          </div>
        </details>
      </article>

      <article class="card">
        <h3>Laws cited</h3>
        <ul class="laws">
          <li v-for="law in decision.law_references" :key="law.law_id">
            <div class="law-head">
              <span class="law-number">{{ law.law_number }}</span>
              <strong>{{ law.title }}</strong>
              <code>{{ law.law_id }}</code>
            </div>
            <p>{{ law.snippet }}</p>
          </li>
        </ul>
        <h3>Critic</h3>
        <p v-if="decision.critic_report.issues.length === 0" class="muted">
          No issues: {{ decision.critic_report.checked_claims }} claims and
          {{ decision.critic_report.checked_law_citations }} law citations checked against the
          evidence provided.
        </p>
        <ul v-else class="issues">
          <li v-for="(issue, i) in decision.critic_report.issues" :key="i">
            <StatusTag :tone="issue.severity === 'error' ? 'critical' : 'warning'" :label="humanize(issue.code)" />
            <span>{{ issue.message }}</span>
          </li>
        </ul>
      </article>
    </div>

    <article class="card">
      <h3>Agent trace</h3>
      <ol class="timeline">
        <li v-for="step in decision.trace" :key="step.step" :class="step.node">
          <span class="node">{{ step.node }}</span>
          <span>{{ step.summary }}</span>
        </li>
      </ol>
    </article>
  </section>
</template>
