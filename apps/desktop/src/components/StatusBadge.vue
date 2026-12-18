<script setup lang="ts">
import { computed } from "vue";

import { statusLabel } from "../i18n";

const props = defineProps<{ status: string }>();

/** The protocol value never changes; only its label is localised. */
const label = computed(() => statusLabel(props.status));

type Tone = "ok" | "accent" | "warn" | "error" | "neutral";

const tone = computed<Tone>(() => {
  switch (props.status) {
    case "ok":
    case "connected":
    case "succeeded":
      return "ok";
    case "waiting_for_confirmation":
      // Needs the user to act: distinct from background work so it reads at a glance.
      return "accent";
    case "degraded":
    case "connecting":
    case "running":
    case "pending":
      return "warn";
    case "error":
    case "failed":
      return "error";
    default:
      return "neutral";
  }
});

/** Only in-flight states breathe; reduced-motion turns the pulse off globally. */
const pulse = computed(() => tone.value === "warn");
</script>

<template>
  <span
    class="badge"
    :class="[`badge--${tone}`, { 'badge--pulse': pulse }]"
    :data-status="status"
    :title="status"
  >
    <span class="badge__dot" aria-hidden="true"></span>
    <span class="badge__label">{{ label }}</span>
  </span>
</template>

<style scoped>
.badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 2px 9px 2px 7px;
  border: 1px solid transparent;
  border-radius: var(--dw-radius-pill);
  font-size: var(--dw-text-xs);
  font-weight: 600;
  line-height: 1.5;
  white-space: nowrap;
}
.badge__dot {
  width: 6px;
  height: 6px;
  flex: none;
  border-radius: 50%;
  background: currentColor;
}
.badge--ok {
  color: var(--dw-ok);
  background: var(--dw-ok-soft);
  border-color: color-mix(in srgb, var(--dw-ok) 30%, transparent);
}
.badge--accent {
  color: var(--dw-accent-text);
  background: var(--dw-accent-soft);
  border-color: color-mix(in srgb, var(--dw-accent) 30%, transparent);
}
.badge--warn {
  color: var(--dw-warn);
  background: var(--dw-warn-soft);
  border-color: color-mix(in srgb, var(--dw-warn) 30%, transparent);
}
.badge--error {
  color: var(--dw-danger);
  background: var(--dw-danger-soft);
  border-color: color-mix(in srgb, var(--dw-danger) 30%, transparent);
}
.badge--neutral {
  color: var(--dw-muted);
  background: var(--dw-surface-hover);
  border-color: color-mix(in srgb, var(--dw-muted) 30%, transparent);
}
.badge--pulse .badge__dot {
  animation: badge-pulse 1.2s ease-in-out infinite;
}
@keyframes badge-pulse {
  0%,
  100% {
    opacity: 1;
    transform: scale(1);
  }
  50% {
    opacity: 0.35;
    transform: scale(0.78);
  }
}
</style>
