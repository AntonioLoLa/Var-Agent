<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from "vue";

import { api, ApiError, type Decision, type EvalCase, type IncidentInput } from "@/api/client";
import DecisionReport from "@/components/DecisionReport.vue";
import IncidentCard from "@/components/IncidentCard.vue";
import ReviewProgress from "@/components/ReviewProgress.vue";
import { humanize, outcomeLabel } from "@/lib/format";

const CATEGORIES = [
  { value: "", label: "All" },
  { value: "goal", label: "Goals" },
  { value: "penalty_decision", label: "Penalties" },
  { value: "direct_red_card", label: "Red cards" },
  { value: "mistaken_identity", label: "Identity" },
];

const examples = ref<EvalCase[]>([]);
const category = ref("");
const selectedId = ref("");
const text = ref("");
const decision = ref<Decision | null>(null);
const traceId = ref<string | null>(null);
const loading = ref(false);
const error = ref("");
const result = ref<HTMLElement | null>(null);

const visible = computed(() =>
  examples.value.filter((e) => !category.value || e.incident.category === category.value),
);
const counts = computed(() => {
  const by: Record<string, number> = { "": examples.value.length };
  for (const e of examples.value) by[e.incident.category] = (by[e.incident.category] ?? 0) + 1;
  return by;
});
const selected = computed(() => examples.value.find((e) => e.case_id === selectedId.value) ?? null);

const parsed = computed<{ incident: IncidentInput | null; error: string }>(() => {
  try {
    return { incident: JSON.parse(text.value) as IncidentInput, error: "" };
  } catch (e) {
    return { incident: null, error: (e as Error).message };
  }
});

// While the JSON is being edited into something invalid, keep showing the last valid incident.
const lastValid = ref<IncidentInput | null>(null);
watch(
  () => parsed.value.incident,
  (incident) => {
    if (incident) lastValid.value = incident;
  },
);
const shown = computed(() => parsed.value.incident ?? lastValid.value);

// Drop the id (each review gets a fresh one) and empty fields, to keep the editor readable.
function toInput(example: EvalCase): IncidentInput {
  const { incident_id: _ignored, ...rest } = example.incident;
  return Object.fromEntries(
    Object.entries(rest).filter(([, v]) => v != null && !(Array.isArray(v) && v.length === 0)),
  ) as IncidentInput;
}

// The label only applies while the example is unedited.
const edited = computed(
  () =>
    !!selected.value &&
    !!parsed.value.incident &&
    JSON.stringify(parsed.value.incident) !== JSON.stringify(toInput(selected.value)),
);
const expected = computed(() => (selected.value && !edited.value ? selected.value.expected_outcome : null));

watch(selectedId, () => {
  if (selected.value) text.value = JSON.stringify(toInput(selected.value), null, 2);
  decision.value = null;
  error.value = "";
});

onMounted(async () => {
  try {
    examples.value = (await api.examples()).data;
    selectedId.value = examples.value[0]?.case_id ?? "";
  } catch (e) {
    error.value = `Could not load the examples: ${(e as Error).message}`;
  }
});

async function review() {
  if (!parsed.value.incident || loading.value) return;
  loading.value = true;
  error.value = "";
  decision.value = null;
  try {
    const response = await api.analyze(parsed.value.incident);
    decision.value = response.data;
    traceId.value = response.traceId;
    await nextTick();
    result.value?.scrollIntoView({ behavior: "smooth", block: "start" });
  } catch (e) {
    error.value = e instanceof ApiError ? `${e.status}: ${e.message}` : (e as Error).message;
  } finally {
    loading.value = false;
  }
}
</script>

<template>
  <div class="review-layout">
    <aside class="incident-picker" aria-label="Incidents">
      <h1>Review an incident</h1>
      <p class="lede">
        Fifty-seven labelled incidents from the evaluation set. Pick one, or edit it, and let the
        agent review it.
      </p>
      <div class="chips" role="radiogroup" aria-label="Category">
        <button
          v-for="c in CATEGORIES"
          :key="c.value"
          type="button"
          role="radio"
          :aria-checked="category === c.value"
          :class="['chip', { active: category === c.value }]"
          @click="category = c.value"
        >
          {{ c.label }} <span class="count">{{ counts[c.value] ?? 0 }}</span>
        </button>
      </div>
      <ul class="incident-list">
        <li v-for="e in visible" :key="e.case_id">
          <button
            type="button"
            :class="['incident-item', { selected: e.case_id === selectedId }]"
            :aria-pressed="e.case_id === selectedId"
            @click="selectedId = e.case_id"
          >
            <strong class="item-title">{{ humanize(e.incident.subtype) }}</strong>
            <span class="item-desc">{{ e.incident.description }}</span>
            <span class="item-foot">
              <span class="item-call">On-field: {{ e.incident.on_field_decision }}</span>
              <span class="item-tags">
                <span v-for="t in e.tags" :key="t" class="tag">{{ humanize(t) }}</span>
                <span class="tag split">{{ e.split }}</span>
              </span>
            </span>
          </button>
        </li>
      </ul>
    </aside>

    <section class="review-main">
      <p v-if="error && !shown" class="error" role="alert">{{ error }}</p>
      <IncidentCard v-if="shown" :incident="shown">
        <div class="run-row">
          <button type="button" class="run" :disabled="loading || !parsed.incident" @click="review">
            {{ loading ? "Reviewing…" : decision ? "Review again" : "Run VAR review" }}
          </button>
          <span v-if="parsed.error" class="label-note">Fix the JSON below to review this incident.</span>
          <span v-else-if="selected && !edited" class="label-note">
            Labelled <strong>{{ outcomeLabel(selected.expected_outcome) }}</strong>
            <span class="muted">{{ " · " + selected.notes }}</span>
          </span>
          <span v-else-if="edited" class="label-note muted">Edited incident: no label to compare with.</span>
        </div>
      </IncidentCard>

      <details class="json-editor" open>
        <summary>Edit as JSON</summary>
        <textarea id="incident" v-model="text" rows="12" spellcheck="false" aria-label="Incident JSON" />
        <p v-if="parsed.error" class="error">Invalid JSON: {{ parsed.error }}</p>
      </details>

      <ReviewProgress v-if="loading" />
      <p v-if="error && shown" class="error" role="alert">{{ error }}</p>
      <div ref="result" class="result-anchor">
        <DecisionReport v-if="decision" :decision="decision" :trace-id="traceId" :expected="expected" />
      </div>
    </section>
  </div>
</template>
