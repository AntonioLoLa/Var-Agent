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
  if (h.llm_provider === "FakeProvider") return "offline stub, no LLM";
  return h.ollama_model_available ? "Ollama ready" : "Ollama model missing";
}
</script>

<template>
  <header class="topbar">
    <RouterLink to="/" class="brand">
      <img src="/favicon.svg" alt="" width="24" height="24" />
      <span>VAR Agent</span>
    </RouterLink>
    <nav>
      <RouterLink to="/">Analyze</RouterLink>
      <RouterLink to="/history">History</RouterLink>
      <RouterLink to="/evaluation">Evaluation</RouterLink>
      <a :href="signozUrl" target="_blank" rel="noopener">Observability ↗</a>
    </nav>
    <span v-if="health" class="health" :class="health.ollama_model_available ? 'ok' : 'warn'">
      <span aria-hidden="true">{{ health.ollama_model_available ? "●" : "▲" }}</span>
      {{ modelLabel(health) }} · {{ health.laws_indexed }} laws indexed
    </span>
    <span v-else-if="healthError" class="health bad"><span aria-hidden="true">✕</span> API unreachable</span>
  </header>
  <main>
    <RouterView />
  </main>
  <footer>
    Decision support only: the referee decides. Law excerpts are summaries of the IFAB Laws of the Game.
  </footer>
</template>
