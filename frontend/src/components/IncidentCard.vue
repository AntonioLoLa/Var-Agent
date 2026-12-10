<script setup lang="ts">
import { computed } from "vue";

import type { IncidentInput } from "@/api/client";
import PitchDiagram from "@/components/PitchDiagram.vue";
import { humanize } from "@/lib/format";

const props = defineProps<{ incident: IncidentInput }>();

const PITCH_KEYS = new Set(["attacker_x", "second_last_defender_x", "last_defender_x", "attack_direction"]);

const hasPitch = computed(() => {
  const s = props.incident.signals ?? {};
  return typeof s.attacker_x === "number" || (props.incident.players ?? []).some((p) => p.location);
});

const checks = computed(() =>
  Object.entries(props.incident.signals ?? {})
    .filter(([key]) => !(hasPitch.value && PITCH_KEYS.has(key)))
    .map(([key, value]) => ({
      key,
      label: humanize(key),
      kind: typeof value === "boolean" ? (value ? "yes" : "no") : "value",
      value:
        typeof value === "boolean"
          ? value ? "Yes" : "No"
          : typeof value === "string"
            ? humanize(value)
            : String(value),
    })),
);
</script>

<template>
  <article class="monitor">
    <header class="monitor-bar">
      <span class="minute">{{ incident.match_minute }}'</span>
      <span class="monitor-title">{{ humanize(incident.subtype) }}</span>
      <span class="monitor-sub">{{ humanize(incident.category) }}</span>
      <span class="on-field">On-field call: <strong>{{ incident.on_field_decision }}</strong></span>
    </header>
    <div class="monitor-body" :class="{ 'with-pitch': hasPitch }">
      <PitchDiagram v-if="hasPitch" :incident="incident" />
      <div class="monitor-text">
        <p class="description">{{ incident.description }}</p>
        <ul v-if="checks.length" class="checklist">
          <li v-for="c in checks" :key="c.key" :class="c.kind">
            <span class="mark" aria-hidden="true">{{ c.kind === "yes" ? "✓" : c.kind === "no" ? "✕" : "·" }}</span>
            <span>{{ c.label }}</span>
            <strong>{{ c.value }}</strong>
          </li>
        </ul>
        <p v-else-if="!hasPitch" class="no-signals">
          No measured signals: the agent has only this description to go on.
        </p>
      </div>
    </div>
    <footer v-if="$slots.default" class="monitor-foot"><slot /></footer>
  </article>
</template>
