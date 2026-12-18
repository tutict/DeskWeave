<script setup lang="ts">
import { useI18n } from "vue-i18n";

import AppSpinner from "./AppSpinner.vue";

defineProps<{ message?: string }>();

const { t } = useI18n();
</script>

<template>
  <div class="state state--loading" role="status" aria-live="polite">
    <AppSpinner size="md" />
    <p>{{ message ?? t("common.loading") }}</p>
  </div>
</template>

<style scoped>
.state {
  display: flex;
  align-items: center;
  gap: var(--dw-space-3);
  padding: var(--dw-space-6);
  color: var(--dw-muted);
  font-size: var(--dw-text-sm);
}
.state p {
  margin: 0;
}
</style>
