<script setup lang="ts">
import { computed, ref, watch } from "vue";

import { api, ApiError, type EvalReport, type EvalSummary } from "@/api/client";
import MetricBars from "@/components/MetricBars.vue";
import StatusTag from "@/components/StatusTag.vue";
import TagMatrix from "@/components/TagMatrix.vue";
import { dateTime, humanize, isAgent, methodLabel, num, outcomeLabel, pct } from "@/lib/format";

const split = ref<"test" | "dev">("test");
const report = ref<EvalReport | null>(null);
const error = ref("");
const loading = ref(false);
const caseMethod = ref("");
const missesOnly = ref(true);

async function load() {
  loading.value = true;
  error.value = "";
  try {
    report.value = (await api.latestEval(split.value)).data;
    const agents = report.value.summaries.filter((s) => isAgent(s.method));
    caseMethod.value = best(agents)?.method ?? report.value.summaries[0]?.method ?? "";
  } catch (e) {
    report.value = null;
    error.value =
      e instanceof ApiError && e.status === 404
        ? `No saved report for the ${split.value} split yet: run \`make docker-eval\`.`
        : (e as Error).message;
  } finally {
    loading.value = false;
  }
}
watch(split, load, { immediate: true });

function best(summaries: EvalSummary[]): EvalSummary | undefined {
  return [...summaries].sort((a, b) => b.accuracy - a.accuracy)[0];
}

const top = computed(() => (report.value ? best(report.value.summaries.filter((s) => isAgent(s.method))) : undefined));
const ruleOnly = computed(() => report.value?.summaries.find((s) => s.method === "baseline/rule_only"));

const cases = computed(() => {
  const rows = report.value?.cases[caseMethod.value] ?? [];
  return missesOnly.value ? rows.filter((r) => r.predicted !== r.expected) : rows;
});
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1>Evaluation</h1>
        <p class="lede">
          The agent against baselines on labelled incidents. Prompts are tuned on <em>dev</em>;
          <em>test</em> is scored once per change.
        </p>
      </div>
      <div class="segmented" role="radiogroup" aria-label="Split">
        <button
          v-for="s in ['test', 'dev'] as const"
          :key="s"
          type="button"
          role="radio"
          :aria-checked="split === s"
          :class="{ active: split === s }"
          @click="split = s"
        >
          {{ s }}
        </button>
      </div>
    </div>

    <p v-if="error" class="placeholder">{{ error }}</p>

    <template v-if="report">
      <div :class="{ stale: loading }">
        <p class="meta">
          {{ dateTime(report.started_at) }} · {{ report.summaries[0]?.n }} cases · dataset
          <code>{{ report.dataset_sha }}</code> · prompt <code>{{ report.prompt_sha }}</code>
        </p>

        <div v-if="top" class="tiles">
          <div class="tile">
            <span class="eyebrow">Best agent accuracy</span>
            <strong>{{ pct(top.accuracy) }}</strong>
            <small>{{ methodLabel(top.method) }}<template v-if="ruleOnly"> · rules alone {{ pct(ruleOnly.accuracy) }}</template></small>
          </div>
          <div class="tile">
            <span class="eyebrow">Macro-F1</span>
            <strong>{{ num(top.macro_f1) }}</strong>
            <small>across outcome classes</small>
          </div>
          <div class="tile">
            <span class="eyebrow">Wrong overturns</span>
            <strong>{{ pct(top.wrong_overturn_rate) }}</strong>
            <small>intervened when it should not</small>
          </div>
          <div class="tile">
            <span class="eyebrow">Law retrieval recall@4</span>
            <strong>{{ pct(report.retrieval_recall) }}</strong>
            <small>expected laws among those retrieved</small>
          </div>
          <div class="tile">
            <span class="eyebrow">Latency p50 / p95</span>
            <strong>{{ num(top.latency_p50, 1) }}s</strong>
            <small>p95 {{ num(top.latency_p95, 1) }}s on a local GPU</small>
          </div>
        </div>

        <div class="grid-2">
          <MetricBars :summaries="report.summaries" metric="accuracy" title="Accuracy" />
          <MetricBars
            :summaries="report.summaries"
            metric="wrong_overturn_rate"
            title="Wrong overturn rate"
            lower-is-better
          />
        </div>

        <TagMatrix :summaries="report.summaries" />

        <article class="card">
          <h3>All metrics</h3>
          <div class="table-scroll">
            <table class="data">
              <thead>
                <tr>
                  <th>Method</th>
                  <th class="num">Accuracy</th>
                  <th class="num">Macro-F1</th>
                  <th class="num">Wrong overturn</th>
                  <th class="num">Missed overturn</th>
                  <th class="num">Inconclusive</th>
                  <th class="num">Avg conf.</th>
                  <th class="num">ECE</th>
                  <th class="num">Critic pass</th>
                  <th class="num">Citation recall</th>
                  <th class="num">p50 s</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="s in report.summaries" :key="s.method">
                  <th scope="row">{{ methodLabel(s.method) }}</th>
                  <td class="num">{{ pct(s.accuracy) }}</td>
                  <td class="num">{{ num(s.macro_f1) }}</td>
                  <td class="num">{{ pct(s.wrong_overturn_rate) }}</td>
                  <td class="num">{{ pct(s.missed_overturn_rate) }}</td>
                  <td class="num">{{ pct(s.inconclusive_rate) }}</td>
                  <td class="num">{{ num(s.avg_confidence) }}</td>
                  <td class="num">{{ num(s.ece) }}</td>
                  <td class="num">{{ pct(s.critic_pass_rate) }}</td>
                  <td class="num">{{ pct(s.citation_recall) }}</td>
                  <td class="num">{{ num(s.latency_p50, 1) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </article>

        <article class="card">
          <div class="card-head">
            <h3>Cases</h3>
            <select v-model="caseMethod" aria-label="Method">
              <option v-for="s in report.summaries" :key="s.method" :value="s.method">
                {{ methodLabel(s.method) }}
              </option>
            </select>
            <label class="check"><input v-model="missesOnly" type="checkbox" /> misses only</label>
          </div>
          <p v-if="cases.length === 0" class="muted">No misses.</p>
          <div v-else class="table-scroll">
            <table class="data">
              <thead>
                <tr>
                  <th>Case</th>
                  <th>Tags</th>
                  <th>Expected</th>
                  <th>Predicted</th>
                  <th class="num">Conf.</th>
                  <th>Critic</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="c in cases" :key="c.case_id">
                  <td><code>{{ c.case_id }}</code></td>
                  <td>{{ c.tags.map(humanize).join(", ") }}</td>
                  <td>{{ outcomeLabel(c.expected) }}</td>
                  <td>
                    <StatusTag
                      :tone="c.predicted === c.expected ? 'good' : 'critical'"
                      :label="c.error ? `error: ${c.error}` : outcomeLabel(c.predicted)"
                    />
                  </td>
                  <td class="num">{{ num(c.confidence) }}</td>
                  <td>{{ c.critic_passed == null ? "—" : c.critic_passed ? "passed" : "rejected" }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </article>
      </div>
    </template>
  </div>
</template>
