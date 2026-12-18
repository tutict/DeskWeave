<script setup lang="ts">
import { useI18n } from "vue-i18n";

import EmptyState from "./EmptyState.vue";
import StatusBadge from "./StatusBadge.vue";
import type { AdapterDescriptor } from "../lib/runtimeClient";
import { adapterText, capabilityText } from "../i18n/presentation";

defineProps<{ adapters: AdapterDescriptor[] }>();

const { t } = useI18n();
</script>

<template>
  <EmptyState
    v-if="adapters.length === 0"
    :title="t('adapters.emptyTitle')"
    :description="t('adapters.emptyDescription')"
    icon="plugins"
  />
  <ul v-else class="adapters">
    <li
      v-for="adapter in adapters"
      :key="adapter.adapter_id"
      class="adapter"
      :data-adapter-id="adapter.adapter_id"
    >
      <div class="adapter__head">
        <strong class="adapter__name" :title="adapter.adapter_id">{{
          adapterText(adapter, "name")
        }}</strong>
        <span class="dw-mono adapter__version">v{{ adapter.version }}</span>
      </div>
      <p class="adapter__desc">{{ adapterText(adapter, "description") }}</p>
      <ul class="capabilities">
        <li v-for="capability in adapter.capabilities" :key="capability.name">
          <StatusBadge :status="capability.risk" />
          <span
            class="capability__name"
            :data-capability="capability.name"
            :title="capability.name"
            >{{ capabilityText(adapter.adapter_id, capability, "name") }}</span
          >
          <span class="capability__desc muted">{{
            capabilityText(adapter.adapter_id, capability, "description")
          }}</span>
        </li>
      </ul>
    </li>
  </ul>
</template>

<style scoped>
.adapters {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: var(--dw-space-3);
}
.adapter {
  border: 1px solid var(--dw-border);
  border-radius: var(--dw-radius-md);
  background: var(--dw-surface-raised);
  padding: var(--dw-space-4);
}
.adapter__head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--dw-space-3);
}
.adapter__name {
  font-size: var(--dw-text-base);
  font-weight: 600;
}
.adapter__version {
  color: var(--dw-muted);
  font-size: var(--dw-text-xs);
}
.adapter__desc {
  margin: var(--dw-space-1) 0 var(--dw-space-3);
  color: var(--dw-muted);
  font-size: var(--dw-text-sm);
}
.capabilities {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: var(--dw-space-2);
  font-size: var(--dw-text-sm);
}
.capabilities li {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  align-items: center;
  column-gap: var(--dw-space-2);
  row-gap: 2px;
}
.capability__desc {
  grid-column: 2;
  font-size: var(--dw-text-xs);
  color: var(--dw-muted);
}
.capability__name {
  color: var(--dw-text-secondary);
}
.muted {
  color: var(--dw-muted);
}
</style>
