<script setup lang="ts">
import { computed } from "vue";

import { traceUrl, type Decision, type DecisionOutcome, type EvidenceItem } from "@/api/client";
import AgentRoute from "@/components/AgentRoute.vue";
import StatusTag from "@/components/StatusTag.vue";
import { dateTime, humanize, outcomeKind, outcomeLabel, pct } from "@/lib/format";

const props = defineProps<{
  decision: Decision;
  traceId?: string | null;
  expected?: DecisionOutcome | null;
}>();

const kind = computed(() => outcomeKind(props.decision.outcome));
const headline = computed(() => {
  const [lead, rest] = outcomeLabel(props.decision.outcome).split(": ");
  return rest ? { kicker: lead, title: rest.charAt(0).toUpperCase() + rest.slice(1) } : { kicker: "VAR", title: lead };
});
const matchesLabel = computed(() =>
  props.expected ? props.expected === props.decision.outcome : null,
);

const STATUS_ORDER = ["observed", "inferred", "unknown"] as const;
const STATUS_HINT = {
  observed: "from the incident",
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
</script>

<template>
  <section class="report">
    <div :class="['verdict', kind]">
      <div class="verdict-main">
        <span class="kicker">{{ headline.kicker }}</span>
        <strong class="verdict-title">{{ headline.title }}</strong>
      </div>
      <div class="confidence">
        <span class="confidence-value">{{ pct(decision.confidence) }}</span>
        <span class="confidence-label">confidence</span>
      </div>
    </div>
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
        :label="matchesLabel ? 'Matches the label' : `Label says: ${outcomeLabel(expected)}`"
      />
      <span class="meta">
        {{ dateTime(decision.created_at) }}
        <template v-if="traceId">
          · <a :href="traceUrl(traceId)" target="_blank" rel="noopener">Open trace ↗</a>
        </template>
      </span>
    </div>

    <p class="rationale">{{ decision.rationale }}</p>

    <article class="panel route-panel">
      <h2>How the agent got there</h2>
      <AgentRoute :steps="decision.trace" />
      <ol class="step-list">
        <li v-for="step in decision.trace" :key="step.step">
          <code>{{ step.node }}</code>
          <span>{{ step.summary }}</span>
        </li>
      </ol>
    </article>

    <div class="two-col">
      <article class="panel">
        <h2>Evidence</h2>
        <div v-for="group in evidenceByStatus" :key="group.status" class="evidence-group">
          <h3>
            <span :class="['fact-chip', group.status]">{{ humanize(group.status) }}</span>
            <small>{{ STATUS_HINT[group.status] }}</small>
          </h3>
          <ul class="evidence">
            <li v-for="item in group.items" :key="item.evidence_id">
              <span>{{ item.summary }}</span>
              <small v-if="item.detail">{{ item.detail }}</small>
              <code>{{ item.evidence_id }}</code>
            </li>
          </ul>
        </div>
        <h2 class="critic-heading">Critic</h2>
        <p v-if="decision.critic_report.issues.length === 0" class="muted">
          No issues: {{ decision.critic_report.checked_claims }}
          {{ decision.critic_report.checked_claims === 1 ? "claim" : "claims" }} and
          {{ decision.critic_report.checked_law_citations }} law citations checked against what
          the agent was given.
        </p>
        <ul v-else class="issues">
          <li v-for="(issue, i) in decision.critic_report.issues" :key="i">
            <StatusTag :tone="issue.severity === 'error' ? 'critical' : 'warning'" :label="humanize(issue.code)" />
            <span>{{ issue.message }}</span>
          </li>
        </ul>
      </article>

      <article class="panel">
        <h2>Laws cited</h2>
        <ul class="laws">
          <li v-for="law in decision.law_references" :key="law.law_id">
            <div class="law-head">
              <span class="law-number">{{ law.law_number }}</span>
              <strong>{{ law.title }}</strong>
            </div>
            <p>{{ law.snippet }}</p>
            <p class="law-source">
              <code>{{ law.law_id }}</code>
              <span v-if="law.page"> · page {{ law.page }}</span>
            </p>
          </li>
        </ul>
      </article>
    </div>
  </section>
</template>
