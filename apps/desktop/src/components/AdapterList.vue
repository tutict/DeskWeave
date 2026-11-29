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
  />
  <ul v-else class="adapters">
    <li
      v-for="adapter in adapters"
      :key="adapter.adapter_id"
      class="adapter"
      :data-adapter-id="adapter.adapter_id"
    >
      <div class="adapter__head">
        <strong :title="adapter.adapter_id">{{ adapterText(adapter, "name") }}</strong>
        <span class="mono muted">v{{ adapter.version }}</span>
      </div>
      <p class="adapter__desc">{{ adapterText(adapter, "description") }}</p>
      <ul class="capabilities">
        <li v-for="capability in adapter.capabilities" :key="capability.name">
          <StatusBadge :status="capability.risk" />
          <span :data-capability="capability.name" :title="capability.name">{{
            capabilityText(adapter.adapter_id, capability, "name")
          }}</span>
          <span class="muted">{{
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
  gap: 1rem;
}
.adapter {
  border: 1px solid var(--dw-border);
  border-radius: 0.5rem;
  padding: 0.9rem;
}
.adapter__head {
  display: flex;
  justify-content: space-between;
  gap: 1rem;
}
.adapter__desc {
  margin: 0.4rem 0 0.6rem;
  color: var(--dw-muted);
  font-size: 0.85rem;
}
.capabilities {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 0.35rem;
  font-size: 0.8rem;
}
.capabilities li {
  display: flex;
  align-items: center;
  gap: 0.5rem;
}
.mono {
  font-family: var(--dw-mono);
}
.muted {
  color: var(--dw-muted);
}
</style>
