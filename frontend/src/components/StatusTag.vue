<script setup lang="ts">
defineProps<{ tone: "good" | "warning" | "critical" | "neutral"; label: string }>();
const ICONS = { good: "✓", warning: "!", critical: "✕", neutral: "•" } as const;
</script>

<template>
  <span :class="['status-tag', tone]"><span aria-hidden="true">{{ ICONS[tone] }}</span> {{ label }}</span>
</template>
