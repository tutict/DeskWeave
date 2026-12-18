<script setup lang="ts">
import { computed } from "vue";

import AppIcon from "./AppIcon.vue";
import type { IconName } from "./icons";

const props = withDefaults(defineProps<{ tone?: "info" | "success" | "warning" | "error" }>(), {
  tone: "info",
});

const icon = computed<IconName>(() => {
  switch (props.tone) {
    case "success":
      return "check-circle";
    case "warning":
    case "error":
      return "alert-triangle";
    default:
      return "info";
  }
});
</script>

<template>
  <div class="notice-banner" :class="`notice-banner--${tone}`">
    <AppIcon :name="icon" :size="16" class="notice-banner__icon" />
    <div class="notice-banner__body"><slot /></div>
    <div v-if="$slots.actions" class="notice-banner__actions"><slot name="actions" /></div>
  </div>
</template>

<style scoped>
.notice-banner {
  display: flex;
  align-items: flex-start;
  gap: var(--dw-space-3);
  padding: var(--dw-space-3) var(--dw-space-4);
  border: 1px solid transparent;
  border-radius: var(--dw-radius-md);
  font-size: var(--dw-text-sm);
  line-height: var(--dw-leading-base);
}
.notice-banner__icon {
  margin-top: 2px;
}
.notice-banner__body {
  flex: 1;
  min-width: 0;
}
.notice-banner__actions {
  display: flex;
  align-items: center;
  gap: var(--dw-space-2);
  flex: none;
}
.notice-banner--info {
  color: var(--dw-info);
  background: var(--dw-info-soft);
  border-color: color-mix(in srgb, var(--dw-info) 30%, transparent);
}
.notice-banner--success {
  color: var(--dw-ok);
  background: var(--dw-ok-soft);
  border-color: color-mix(in srgb, var(--dw-ok) 30%, transparent);
}
.notice-banner--warning {
  color: var(--dw-warn);
  background: var(--dw-warn-soft);
  border-color: color-mix(in srgb, var(--dw-warn) 30%, transparent);
}
.notice-banner--error {
  color: var(--dw-danger);
  background: var(--dw-danger-soft);
  border-color: color-mix(in srgb, var(--dw-danger) 30%, transparent);
}
.notice-banner :deep(details) {
  color: inherit;
}
</style>
