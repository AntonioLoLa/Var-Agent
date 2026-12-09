<script setup lang="ts">
import { onMounted, ref } from "vue";

import { api, type DecisionSummary } from "@/api/client";
import StatusTag from "@/components/StatusTag.vue";
import { dateTime, outcomeKind, outcomeLabel, pct } from "@/lib/format";

const decisions = ref<DecisionSummary[] | null>(null);
const error = ref("");

onMounted(async () => {
  try {
    decisions.value = (await api.decisions(100)).data;
  } catch (e) {
    error.value = (e as Error).message;
  }
});
</script>

<template>
  <div class="page">
    <h1>Decision history</h1>
    <p class="lede">Every review is stored with its evidence, citations, critic report and trace.</p>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-else-if="decisions && decisions.length === 0" class="placeholder">
      No decisions yet. <RouterLink to="/">Review an incident</RouterLink>.
    </p>
    <div v-else-if="decisions" class="table-scroll card">
      <table class="data">
        <thead>
          <tr>
            <th>When</th>
            <th>Outcome</th>
            <th class="num">Confidence</th>
            <th>Critic</th>
            <th>Incident</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="d in decisions" :key="d.decision_id">
            <td>
              <RouterLink :to="{ name: 'decision', params: { id: d.decision_id } }">
                {{ dateTime(d.created_at) }}
              </RouterLink>
            </td>
            <td><span :class="['outcome-inline', outcomeKind(d.outcome)]">{{ outcomeLabel(d.outcome) }}</span></td>
            <td class="num">{{ pct(d.confidence) }}</td>
            <td>
              <StatusTag :tone="d.passed_critic ? 'good' : 'critical'" :label="d.passed_critic ? 'passed' : 'rejected'" />
            </td>
            <td><code>{{ d.incident_id }}</code></td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
