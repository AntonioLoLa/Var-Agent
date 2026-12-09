<script setup lang="ts">
import { computed } from "vue";

import type { EvalSummary } from "@/api/client";
import { humanize, methodLabel, pct } from "@/lib/format";

const props = defineProps<{ summaries: EvalSummary[] }>();

// Sequential blue, light to dark; the darker half takes white text.
const STEPS = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"];

const tags = computed(() =>
  [...new Set(props.summaries.flatMap((s) => Object.keys(s.by_tag)))].sort(),
);

function cell(summary: EvalSummary, tag: string) {
  const entry = summary.by_tag[tag];
  if (!entry) return null;
  const [ok, n] = entry as [number, number];
  const rate = n ? ok / n : 0;
  const step = Math.min(STEPS.length - 1, Math.floor(rate * STEPS.length));
  return { ok, n, rate, bg: STEPS[step], dark: step >= 3 };
}
</script>

<template>
  <figure class="chart matrix">
    <figcaption>
      <strong>Accuracy by case tag</strong>
      <small>correct / cases; darker is better</small>
    </figcaption>
    <div class="table-scroll">
      <table>
        <thead>
          <tr>
            <th>Tag</th>
            <th v-for="s in summaries" :key="s.method">{{ methodLabel(s.method) }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="tag in tags" :key="tag">
            <th scope="row">{{ humanize(tag) }}</th>
            <td v-for="s in summaries" :key="s.method">
              <template v-for="c in [cell(s, tag)]" :key="tag">
                <span
                  v-if="c"
                  class="heat"
                  :style="{ background: c.bg, color: c.dark ? '#ffffff' : '#0b0b0b' }"
                  :title="`${methodLabel(s.method)} · ${humanize(tag)}: ${c.ok}/${c.n} (${pct(c.rate)})`"
                >
                  {{ c.ok }}/{{ c.n }}
                </span>
                <span v-else class="muted">—</span>
              </template>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </figure>
</template>
