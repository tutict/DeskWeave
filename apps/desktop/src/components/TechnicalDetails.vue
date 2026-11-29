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
  margin-top: 0.35rem;
  color: var(--dw-muted);
  font-size: 0.75rem;
}
summary {
  cursor: pointer;
}
summary:focus-visible {
  outline: 2px solid var(--dw-accent);
  outline-offset: 3px;
}
pre {
  margin: 0.5rem 0;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  font: inherit;
  font-family: var(--dw-mono);
}
</style>
