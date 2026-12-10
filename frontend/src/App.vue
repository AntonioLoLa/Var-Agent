<script setup lang="ts">
import { onMounted, ref } from "vue";

import { api, signozUrl, type HealthStatus } from "@/api/client";

const health = ref<HealthStatus | null>(null);
const healthError = ref(false);

onMounted(async () => {
  try {
    health.value = (await api.health()).data;
  } catch {
    healthError.value = true;
  }
});

function modelLabel(h: HealthStatus): string {
  if (h.llm_provider === "FakeProvider") return "Offline stub, no LLM";
  return h.ollama_model_available ? "Local LLM ready" : "LLM model missing";
}
</script>

<template>
  <header class="topbar">
    <div class="topbar-inner">
      <RouterLink to="/" class="brand" aria-label="VAR Agent home">
        <span class="brand-mark">VAR</span>
        <span class="brand-name">Agent</span>
      </RouterLink>
      <nav aria-label="Main">
        <RouterLink to="/" class="nav-link" :class="{ active: $route.name === 'analyze' }">Review</RouterLink>
        <RouterLink to="/history" class="nav-link" :class="{ active: String($route.name).startsWith('history') || $route.name === 'decision' }">History</RouterLink>
        <RouterLink to="/evaluation" class="nav-link" :class="{ active: $route.name === 'evaluation' }">Evaluation</RouterLink>
        <a :href="signozUrl" target="_blank" rel="noopener" class="nav-link">Traces ↗</a>
      </nav>
      <span v-if="health" class="health" :class="health.ollama_model_available ? 'ok' : 'warn'">
        <span class="dot" aria-hidden="true" />
        {{ modelLabel(health) }} · {{ health.laws_indexed }} law sections
      </span>
      <span v-else-if="healthError" class="health bad"><span class="dot" aria-hidden="true" /> API unreachable</span>
    </div>
  </header>
  <main>
    <RouterView />
  </main>
  <footer>
    Decision support only: the referee decides.
    <template v-if="health">Law text: {{ health.law_corpus }}.</template>
  </footer>
</template>
