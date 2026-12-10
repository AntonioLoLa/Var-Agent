<script setup lang="ts">
import AgentRoute from "@/components/AgentRoute.vue";
</script>

<template>
  <div class="panel progress" role="status" aria-live="polite">
    <AgentRoute active="reason" />
    <p>
      The tools and law retrieval take milliseconds; the local LLM is now reasoning over the
      evidence. This usually takes a few seconds.
    </p>
  </div>
</template>
