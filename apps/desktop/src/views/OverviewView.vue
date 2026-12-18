<script setup lang="ts">
import { computed } from "vue";
import { useI18n } from "vue-i18n";

import AdapterList from "../components/AdapterList.vue";
import CopyButton from "../components/CopyButton.vue";
import PageHeader from "../components/PageHeader.vue";
import StatusBadge from "../components/StatusBadge.vue";
import TechnicalDetails from "../components/TechnicalDetails.vue";
import { componentLabel, componentPresentation } from "../i18n/presentation";
import type { AdapterDescriptor, RuntimeHealth } from "../lib/runtimeClient";

const props = defineProps<{ health: RuntimeHealth | null; adapters: AdapterDescriptor[] }>();

const { t, n } = useI18n();
const components = computed(() =>
  (props.health?.components ?? []).map((component) => ({
    ...component,
    label: componentLabel(component.name),
    ...componentPresentation(component),
  })),
);
</script>

<template>
  <section class="page overview-page">
    <PageHeader :title="t('overview.title')" :description="t('overview.description')" />

    <div v-if="health" class="status-strip">
      <StatusBadge :status="health.state" />
      <span class="status-strip__meta">{{
        t("overview.healthMeta", {
          version: health.version,
          schema: n(health.schema_version, "integer"),
        })
      }}</span>
    </div>

    <article v-if="health" class="card">
      <header class="card__header">
        <h2>{{ t("overview.healthTitle") }}</h2>
      </header>
      <dl class="facts">
        <div>
          <dt>{{ t("overview.database") }}</dt>
          <dd class="path">
            <span class="path__value dw-mono" :title="health.database_path">{{
              health.database_path
            }}</span>
            <CopyButton :value="health.database_path" />
          </dd>
        </div>
        <div>
          <dt>{{ t("overview.uptime") }}</dt>
          <dd class="dw-mono">
            {{ t("overview.uptimeValue", { seconds: n(health.uptime_seconds, "decimal1") }) }}
          </dd>
        </div>
      </dl>
      <ul class="components">
        <li v-for="component in components" :key="component.name" :data-component="component.name">
          <span class="components__label">{{ component.label }}</span>
          <div class="components__detail">
            <span class="components__message">{{ component.message }}</span>
            <TechnicalDetails :detail="component.diagnostic" />
          </div>
        </li>
      </ul>
    </article>

    <article class="card">
      <header class="card__header">
        <h2>{{ t("overview.adaptersTitle") }}</h2>
        <span class="card__meta">
          {{
            t(
              "overview.adaptersRegistered",
              { count: n(adapters.length, "integer") },
              adapters.length,
            )
          }}
        </span>
      </header>
      <AdapterList :adapters="adapters" />
    </article>
  </section>
</template>

<style scoped>
.overview-page {
  display: grid;
  gap: var(--dw-space-5);
}
.status-strip {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--dw-space-3);
  padding: var(--dw-space-3) var(--dw-space-4);
  border: 1px solid var(--dw-border);
  border-radius: var(--dw-radius-md);
  background: var(--dw-surface-raised);
}
.status-strip__meta {
  color: var(--dw-muted);
  font-size: var(--dw-text-sm);
  font-variant-numeric: tabular-nums;
}
.card {
  border: 1px solid var(--dw-border);
  border-radius: var(--dw-radius-lg);
  padding: var(--dw-space-5) var(--dw-space-6);
  background: var(--dw-surface);
  box-shadow: var(--dw-shadow-sm);
}
.card__header {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--dw-space-3);
  margin-bottom: var(--dw-space-4);
}
.card__header h2 {
  margin: 0;
  font-size: var(--dw-text-md);
  font-weight: 600;
  line-height: var(--dw-leading-tight);
  letter-spacing: -0.01em;
}
.card__meta {
  color: var(--dw-muted);
  font-size: var(--dw-text-xs);
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
.facts {
  display: grid;
  grid-template-columns: minmax(0, 1.6fr) minmax(160px, 1fr);
  gap: var(--dw-space-4);
  margin: 0 0 var(--dw-space-4);
}
.facts dt {
  color: var(--dw-muted);
  font-size: var(--dw-text-xs);
  letter-spacing: 0.04em;
}
.facts dd {
  margin: var(--dw-space-1) 0 0;
  color: var(--dw-text);
}
.path {
  display: flex;
  align-items: center;
  gap: var(--dw-space-1);
  min-width: 0;
}
.path__value {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: var(--dw-text-xs);
}
.components {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 0;
  border-top: 1px solid var(--dw-border);
}
.components li {
  display: grid;
  grid-template-columns: 140px minmax(0, 1fr);
  gap: var(--dw-space-3);
  align-items: start;
  padding: var(--dw-space-3) 0;
  border-bottom: 1px solid var(--dw-border);
  font-size: var(--dw-text-sm);
}
.components li:last-child {
  border-bottom: none;
  padding-bottom: 0;
}
.components__label {
  font-weight: 600;
  color: var(--dw-text);
}
.components__detail {
  min-width: 0;
  color: var(--dw-muted);
}
.components__message {
  color: var(--dw-text-secondary);
}
@media (max-width: 1120px) {
  .facts {
    grid-template-columns: minmax(0, 1fr);
  }
}
@media (max-width: 920px) {
  .components li {
    grid-template-columns: minmax(0, 1fr);
    gap: var(--dw-space-1);
  }
}
</style>
