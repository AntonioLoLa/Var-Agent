<script setup lang="ts">
import { computed } from "vue";

import type { EvalSummary } from "@/api/client";
import { humanize, methodLabel, pct } from "@/lib/format";

const props = defineProps<{ summaries: EvalSummary[] }>();

// Sequential pitch green, light to dark; the darker half takes white text.
const STEPS = ["#dcf2e5", "#b4e1c6", "#84cca3", "#4fb37f", "#1c8455", "#0f7446", "#075431"];

const tags = computed(() =>
  [...new Set(props.summaries.flatMap((s) => Object.keys(s.by_tag)))].sort(),
);

function cell(summary: EvalSummary, tag: string) {
  const entry = summary.by_tag[tag];
  if (!entry) return null;
  const [ok, n] = entry as [number, number];
  const rate = n ? ok / n : 0;
  const step = Math.min(STEPS.length - 1, Math.floor(rate * STEPS.length));
  return { ok, n, rate, bg: STEPS[step], dark: step >= 4 };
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
