<script setup lang="ts">
import { computed } from "vue";

import type { IncidentInput } from "@/api/client";

const props = defineProps<{ incident: IncidentInput }>();

// Pitch drawn 105 x 68 (metres); the API grid is 0-100 on both axes.
const W = 105;
const H = 68;
const sx = (x: number) => (x / 100) * W;
const sy = (y: number) => (y / 100) * H;

const players = computed(() =>
  (props.incident.players ?? [])
    .filter((p) => p.location)
    .map((p) => ({
      id: p.player_id,
      label: p.name || p.player_id,
      role: p.role,
      x: sx(p.location!.x),
      y: sy(p.location!.y),
    })),
);

const signal = (key: string): number | null => {
  const value = props.incident.signals?.[key];
  return typeof value === "number" ? value : null;
};

const lines = computed(() => {
  const attacker = signal("attacker_x");
  const defender = signal("second_last_defender_x") ?? signal("last_defender_x");
  const raw = [
    { key: "a", label: "Attacker", value: attacker, cls: "attacker" },
    { key: "d", label: "2nd-last defender", value: defender, cls: "defender" },
  ].filter((l): l is typeof l & { value: number } => l.value != null);
  // Labels point away from the other line, then flip inward near a goal line.
  const mean = raw.reduce((sum, l) => sum + l.value, 0) / Math.max(raw.length, 1);
  return raw.map((l, i) => {
    let right = raw.length === 1 ? l.value < 50 : l.value >= mean;
    if (l.value > 80) right = false;
    if (l.value < 20) right = true;
    return {
      ...l,
      x: sx(l.value),
      y: 5 + i * 5,
      anchor: right ? "start" : "end",
      dx: right ? 1.4 : -1.4,
      text: `${l.label} ${l.value.toFixed(1)}`,
    };
  });
});

const gap = computed(() => {
  const [a, b] = lines.value;
  if (!a || !b) return null;
  const direction = props.incident.signals?.attack_direction === "decreasing" ? -1 : 1;
  return { x1: Math.min(a.x, b.x), x2: Math.max(a.x, b.x), margin: (a.value - b.value) * direction };
});

const direction = computed(() => props.incident.signals?.attack_direction);
const location = computed(() => props.incident.location);
const stripes = Array.from({ length: 10 }, (_, i) => i);
</script>

<template>
  <figure class="pitch">
    <svg :viewBox="`-2 -2 ${W + 4} ${H + 4}`" role="img" aria-label="Positions on the pitch for this incident">
      <rect :width="W" :height="H" class="turf" />
      <rect v-for="i in stripes" :key="i" :x="i * (W / 10)" y="0" :width="W / 20" :height="H" class="stripe" />
      <g class="markings">
        <rect :width="W" :height="H" />
        <line :x1="W / 2" y1="0" :x2="W / 2" :y2="H" />
        <circle :cx="W / 2" :cy="H / 2" r="9.15" />
        <rect x="0" :y="(H - 40.3) / 2" width="16.5" height="40.3" />
        <rect :x="W - 16.5" :y="(H - 40.3) / 2" width="16.5" height="40.3" />
        <rect x="0" :y="(H - 18.3) / 2" width="5.5" height="18.3" />
        <rect :x="W - 5.5" :y="(H - 18.3) / 2" width="5.5" height="18.3" />
        <circle cx="11" :cy="H / 2" r="0.45" class="spot" />
        <circle :cx="W - 11" :cy="H / 2" r="0.45" class="spot" />
      </g>
      <rect v-if="gap" :x="gap.x1" y="0" :width="gap.x2 - gap.x1" :height="H" class="gap" />
      <g v-for="l in lines" :key="l.key" :class="['offside-line', l.cls]">
        <line :x1="l.x" y1="0" :x2="l.x" :y2="H" />
        <text :x="l.x + l.dx" :y="l.y" :text-anchor="l.anchor">{{ l.text }}</text>
      </g>
      <text v-if="direction" :x="W / 4" :y="H - 2.5" text-anchor="middle" class="direction">
        {{ direction === "decreasing" ? "← Attacking" : "Attacking →" }}
      </text>
      <g v-if="location" class="incident-spot">
        <circle :cx="sx(location.x)" :cy="sy(location.y)" r="2.4" />
      </g>
      <g v-for="p in players" :key="p.id" :class="['player', p.role]">
        <title>{{ p.label }} ({{ p.role }})</title>
        <circle :cx="p.x" :cy="p.y" r="1.8" />
        <text :x="p.x" :y="p.y + 4.6" text-anchor="middle">{{ p.label }}</text>
      </g>
    </svg>
    <figcaption v-if="gap" class="gap-caption">
      Margin <strong>{{ gap.margin > 0 ? "+" : "" }}{{ gap.margin.toFixed(2) }}</strong>
      {{ gap.margin > 0 ? "beyond the second-last defender" : "behind the second-last defender" }}
    </figcaption>
  </figure>
</template>
