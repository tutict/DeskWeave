<script setup lang="ts">
import { useI18n } from "vue-i18n";

defineProps<{ detail?: string | null }>();
const { t } = useI18n();
</script>

<template>
  <details v-if="detail" class="diagnostic">
    <summary>{{ t("common.details") }}</summary>
    <pre>{{ detail }}</pre>
  </details>
</template>

<style scoped>
.diagnostic {
  margin-top: var(--dw-space-1);
  color: inherit;
  font-size: var(--dw-text-xs);
  opacity: 0.88;
}
summary {
  cursor: pointer;
  width: fit-content;
  border-radius: var(--dw-radius-sm);
}
summary:focus-visible {
  outline: none;
  box-shadow: var(--dw-focus-ring);
}
summary:hover {
  color: var(--dw-text);
}
pre {
  margin: var(--dw-space-2) 0 0;
  padding: var(--dw-space-2) var(--dw-space-3);
  border: 1px solid color-mix(in srgb, currentColor 22%, transparent);
  border-radius: var(--dw-radius-sm);
  background: color-mix(in srgb, currentColor 6%, transparent);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  font-family: var(--dw-font-mono);
  font-variant-numeric: tabular-nums;
}
</style>
