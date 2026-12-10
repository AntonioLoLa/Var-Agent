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
const finding = computed(() => {
  if (!top.value || !ruleOnly.value) return "Evaluation";
  return `The agent gets ${pct(top.value.accuracy)} of ${split.value} incidents right; the same rules without an LLM get ${pct(ruleOnly.value.accuracy)}`;
});

const METRIC_HELP: Record<string, string> = {
  accuracy: "Share of incidents where the decision matches the label.",
  macro_f1: "F1 averaged over outcome classes, so rare outcomes count as much as common ones.",
  wrong: "Overturned a call that was correct: the costly VAR error.",
  missed: "Left a wrong call standing.",
  inconclusive: "Declined to decide.",
  conf: "Mean confidence the agent reported.",
  ece: "Expected calibration error: the gap between confidence and actual accuracy. Lower is better.",
  critic: "Drafts the deterministic critic accepted.",
  citation: "Expected laws among those the agent cited.",
  p50: "Median seconds per decision.",
};

const cases = computed(() => {
  const rows = report.value?.cases[caseMethod.value] ?? [];
  return missesOnly.value ? rows.filter((r) => r.predicted !== r.expected) : rows;
});
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1>{{ finding }}</h1>
        <p class="lede">
          Labelled incidents, scored against three baselines. Prompts are tuned on <em>dev</em>;
          <em>test</em> is held out and scored once per change.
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

    <p v-if="error" class="empty">{{ error }}</p>

    <template v-if="report">
      <div :class="{ stale: loading }">
        <p class="meta">
          {{ dateTime(report.started_at) }} · {{ report.summaries[0]?.n }} cases · dataset
          <code>{{ report.dataset_sha }}</code> · prompt <code>{{ report.prompt_sha }}</code> ·
          {{ report.law_corpus }}
        </p>

        <div v-if="top" class="tiles">
          <div class="tile lead">
            <span class="tile-label">Correct decisions</span>
            <strong>{{ pct(top.accuracy) }}</strong>
            <small>{{ methodLabel(top.method) }}<template v-if="ruleOnly">, against {{ pct(ruleOnly.accuracy) }} for the rules alone</template></small>
          </div>
          <div class="tile">
            <span class="tile-label">Wrong overturns</span>
            <strong>{{ pct(top.wrong_overturn_rate) }}</strong>
            <small>correct calls it overturned</small>
          </div>
          <div class="tile">
            <span class="tile-label">Macro-F1</span>
            <strong>{{ num(top.macro_f1) }}</strong>
            <small>rare outcomes weigh as much as common ones</small>
          </div>
          <div class="tile">
            <span class="tile-label">Right laws retrieved</span>
            <strong>{{ pct(report.retrieval_recall) }}</strong>
            <small>expected laws among the {{ report.retrieval_top_k }} retrieved</small>
          </div>
          <div class="tile">
            <span class="tile-label">Time per decision</span>
            <strong>{{ num(top.latency_p50, 1) }} s</strong>
            <small>typical; 95% finish within {{ num(top.latency_p95, 1) }} s on a local GPU</small>
          </div>
        </div>

        <div class="two-col">
          <MetricBars :summaries="report.summaries" metric="accuracy" title="Accuracy" />
          <MetricBars
            :summaries="report.summaries"
            metric="wrong_overturn_rate"
            title="Wrong overturn rate"
            lower-is-better
          />
        </div>

        <TagMatrix :summaries="report.summaries" />

        <article class="panel">
          <h2>All metrics</h2>
          <div class="table-scroll">
            <table class="data">
              <thead>
                <tr>
                  <th>Method</th>
                  <th class="num"><abbr :title="METRIC_HELP.accuracy">Accuracy</abbr></th>
                  <th class="num"><abbr :title="METRIC_HELP.macro_f1">Macro-F1</abbr></th>
                  <th class="num"><abbr :title="METRIC_HELP.wrong">Wrong overturn</abbr></th>
                  <th class="num"><abbr :title="METRIC_HELP.missed">Missed overturn</abbr></th>
                  <th class="num"><abbr :title="METRIC_HELP.inconclusive">Inconclusive</abbr></th>
                  <th class="num"><abbr :title="METRIC_HELP.conf">Avg conf.</abbr></th>
                  <th class="num"><abbr :title="METRIC_HELP.ece">ECE</abbr></th>
                  <th class="num"><abbr :title="METRIC_HELP.critic">Critic pass</abbr></th>
                  <th class="num"><abbr :title="METRIC_HELP.citation">Citation recall</abbr></th>
                  <th class="num"><abbr :title="METRIC_HELP.p50">p50 s</abbr></th>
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

        <article class="panel">
          <div class="panel-head">
            <h2>Cases</h2>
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
