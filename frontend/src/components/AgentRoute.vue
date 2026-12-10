<script setup lang="ts">
import { computed } from "vue";

import type { Decision } from "@/api/client";

type Step = Decision["trace"][number];

const props = defineProps<{ steps?: Step[]; active?: string }>();

const STATIONS = [
  { node: "classify_incident", label: "Classify", kind: "tool" },
  { node: "gather_evidence", label: "Evidence", kind: "tool" },
  { node: "retrieve_laws", label: "Laws", kind: "tool" },
  { node: "reason", label: "Reason", kind: "llm" },
  { node: "critic", label: "Critic", kind: "tool" },
  { node: "finalize", label: "Decide", kind: "tool" },
] as const;

const stations = computed(() => {
  const order = STATIONS.findIndex((s) => s.node === props.active);
  return STATIONS.map((s, i) => {
    const runs = (props.steps ?? []).filter((step) => step.node === s.node);
    const state = props.steps
      ? runs.length ? "done" : "skipped"
      : order === -1 ? "pending" : i < order ? "done" : i === order ? "active" : "pending";
    return { ...s, runs: runs.length, state };
  });
});
</script>

<template>
  <ol class="route" aria-label="Agent pipeline">
    <li v-for="s in stations" :key="s.node" :class="['station', s.kind, s.state]">
      <span class="stop" aria-hidden="true" />
      <span class="station-label">
        {{ s.label }}
        <small v-if="s.kind === 'llm'">LLM</small>
        <small v-if="s.runs > 1" class="runs">×{{ s.runs }}</small>
      </span>
    </li>
  </ol>
</template>
