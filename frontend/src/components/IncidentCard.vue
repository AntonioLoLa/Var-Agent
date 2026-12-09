<script setup lang="ts">
import { computed } from "vue";

import type { IncidentInput } from "@/api/client";
import PitchDiagram from "@/components/PitchDiagram.vue";
import { humanize } from "@/lib/format";

const props = defineProps<{ incident: IncidentInput }>();

const signals = computed(() =>
  Object.entries(props.incident.signals ?? {}).map(([key, value]) => ({
    key: humanize(key),
    value: typeof value === "boolean" ? (value ? "yes" : "no") : String(value),
  })),
);
</script>

<template>
  <article class="card incident">
    <div class="incident-head">
      <span class="pill">{{ humanize(incident.category) }}</span>
      <span class="pill subtle">{{ humanize(incident.subtype) }}</span>
      <span class="muted">{{ incident.match_minute }}'</span>
    </div>
    <p>{{ incident.description }}</p>
    <p class="muted">On-field decision: <strong>{{ incident.on_field_decision }}</strong></p>
    <PitchDiagram :incident="incident" />
    <dl v-if="signals.length" class="signals">
      <template v-for="s in signals" :key="s.key">
        <dt>{{ s.key }}</dt>
        <dd>{{ s.value }}</dd>
      </template>
    </dl>
    <p v-else class="muted">No measured signals: the agent has only the description to go on.</p>
  </article>
</template>
