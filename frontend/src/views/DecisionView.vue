<script setup lang="ts">
import { onMounted, ref } from "vue";

import { api, type Decision } from "@/api/client";
import DecisionReport from "@/components/DecisionReport.vue";

const props = defineProps<{ id: string }>();
const decision = ref<Decision | null>(null);
const error = ref("");

onMounted(async () => {
  try {
    decision.value = (await api.decision(props.id)).data;
  } catch (e) {
    error.value = (e as Error).message;
  }
});
</script>

<template>
  <div class="page">
    <RouterLink to="/history" class="back">← History</RouterLink>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <DecisionReport v-else-if="decision" :decision="decision" />
  </div>
</template>
