<script setup lang="ts">
import { computed, ref } from "vue";

import type { EvalSummary } from "@/api/client";
import { isAgent, methodLabel, pct } from "@/lib/format";

const props = defineProps<{
  summaries: EvalSummary[];
  metric: keyof EvalSummary;
  title: string;
  lowerIsBetter?: boolean;
}>();

const rows = computed(() =>
  props.summaries.map((s) => {
    const value = s[props.metric];
    return {
      method: s.method,
      label: methodLabel(s.method),
      agent: isAgent(s.method),
      value: typeof value === "number" ? value : null,
      n: s.n,
    };
  }),
);
const max = computed(() => Math.max(1, ...rows.value.map((r) => r.value ?? 0)));
const hovered = ref<string | null>(null);
</script>

<template>
  <figure class="chart bars">
    <figcaption>
      <strong>{{ title }}</strong>
      <small>{{ lowerIsBetter ? "lower is better" : "higher is better" }}</small>
    </figcaption>
    <div class="bar-rows" role="list">
      <div
        v-for="r in rows"
        :key="r.method"
        class="bar-row"
        role="listitem"
        tabindex="0"
        :class="{ hovered: hovered === r.method }"
        @pointerenter="hovered = r.method"
        @pointerleave="hovered = null"
        @focus="hovered = r.method"
        @blur="hovered = null"
      >
        <span class="bar-label">{{ r.label }}</span>
        <span class="bar-track">
          <span
            v-if="r.value != null"
            :class="['bar', r.agent ? 'agent' : 'baseline']"
            :style="{ width: `${(r.value / max) * 100}%` }"
          />
          <span class="bar-value">{{ pct(r.value) }}</span>
          <span v-if="hovered === r.method" class="tooltip" role="tooltip">
            <strong>{{ pct(r.value, 1) }}</strong> {{ title.toLowerCase() }} · {{ r.label }} · n={{ r.n }}
          </span>
        </span>
      </div>
    </div>
    <div class="legend">
      <span class="key agent">LLM agent</span>
      <span class="key baseline">Baseline</span>
    </div>
  </figure>
</template>
