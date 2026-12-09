<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";

import { api, ApiError, type Decision, type EvalCase, type IncidentInput } from "@/api/client";
import DecisionReport from "@/components/DecisionReport.vue";
import IncidentCard from "@/components/IncidentCard.vue";
import { humanize, outcomeLabel } from "@/lib/format";

const examples = ref<EvalCase[]>([]);
const selectedId = ref("");
const text = ref("");
const decision = ref<Decision | null>(null);
const traceId = ref<string | null>(null);
const loading = ref(false);
const error = ref("");

const selected = computed(() => examples.value.find((e) => e.case_id === selectedId.value) ?? null);

const grouped = computed(() => {
  const groups = new Map<string, EvalCase[]>();
  for (const e of examples.value) {
    const key = humanize(e.incident.category);
    groups.set(key, [...(groups.get(key) ?? []), e]);
  }
  return [...groups.entries()];
});

const parsed = computed<{ incident: IncidentInput | null; error: string }>(() => {
  try {
    return { incident: JSON.parse(text.value) as IncidentInput, error: "" };
  } catch (e) {
    return { incident: null, error: (e as Error).message };
  }
});

// The label only applies while the example is unedited.
const expected = computed(() => {
  if (!selected.value || !parsed.value.incident) return null;
  return JSON.stringify(parsed.value.incident) === JSON.stringify(stripId(selected.value))
    ? selected.value.expected_outcome
    : null;
});

// Drop the id (each review gets a fresh one) and empty fields, to keep the editor readable.
function stripId(example: EvalCase): IncidentInput {
  const { incident_id: _ignored, ...rest } = example.incident;
  return Object.fromEntries(
    Object.entries(rest).filter(([, v]) => v != null && !(Array.isArray(v) && v.length === 0)),
  ) as IncidentInput;
}

watch(selectedId, () => {
  if (selected.value) text.value = JSON.stringify(stripId(selected.value), null, 2);
  decision.value = null;
  error.value = "";
});

onMounted(async () => {
  try {
    examples.value = (await api.examples()).data;
    selectedId.value = examples.value[0]?.case_id ?? "";
  } catch (e) {
    error.value = `Could not load examples: ${(e as Error).message}`;
  }
});

async function analyze() {
  if (!parsed.value.incident) return;
  loading.value = true;
  error.value = "";
  try {
    const result = await api.analyze(parsed.value.incident);
    decision.value = result.data;
    traceId.value = result.traceId;
  } catch (e) {
    error.value = e instanceof ApiError ? `${e.status}: ${e.message}` : (e as Error).message;
  } finally {
    loading.value = false;
  }
}
</script>

<template>
  <div class="page analyze">
    <section class="input-panel">
      <h1>Review an incident</h1>
      <p class="lede">
        Pick a labelled incident or write your own. The agent gathers evidence with deterministic
        tools, retrieves the relevant laws, asks the LLM for a decision and lets a rule-based critic
        reject anything ungrounded.
      </p>
      <label for="example">Example</label>
      <select id="example" v-model="selectedId">
        <optgroup v-for="[category, items] in grouped" :key="category" :label="category">
          <option v-for="e in items" :key="e.case_id" :value="e.case_id">
            {{ humanize(e.case_id) }} · {{ e.split }} · {{ e.tags.join(", ") }}
          </option>
        </optgroup>
      </select>
      <p v-if="selected" class="note">
        <strong>Label:</strong> {{ outcomeLabel(selected.expected_outcome) }}. {{ selected.notes }}
      </p>
      <label for="incident">Incident JSON</label>
      <textarea id="incident" v-model="text" rows="14" spellcheck="false" />
      <p v-if="parsed.error" class="error">Invalid JSON: {{ parsed.error }}</p>
      <button type="button" :disabled="loading || !parsed.incident" @click="analyze">
        {{ loading ? "Reviewing… (the local LLM can take a few seconds)" : "Run VAR review" }}
      </button>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
    </section>

    <section class="output-panel" :class="{ stale: loading }">
      <IncidentCard v-if="parsed.incident" :incident="parsed.incident" />
      <DecisionReport v-if="decision" :decision="decision" :trace-id="traceId" :expected="expected" />
      <p v-else-if="!loading" class="placeholder">Run the review to see the decision, its evidence and the agent trace.</p>
    </section>
  </div>
</template>
