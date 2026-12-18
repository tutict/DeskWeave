<script setup lang="ts">
import { useI18n } from "vue-i18n";

import EmptyState from "../components/EmptyState.vue";
import PageHeader from "../components/PageHeader.vue";

const { t } = useI18n();
</script>

<template>
  <section class="page logs-page">
    <PageHeader :title="t('logs.title')" :description="t('logs.description')" />
    <EmptyState
      :title="t('logs.emptyTitle')"
      :description="t('logs.emptyDescription')"
      icon="logs"
      :heading-level="2"
    />
  </section>
</template>

<style scoped>
.logs-page {
  display: grid;
  gap: var(--dw-space-6);
}
</style>
