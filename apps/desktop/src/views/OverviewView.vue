<script setup lang="ts">
import { computed } from "vue";
import { useI18n } from "vue-i18n";

import AdapterList from "../components/AdapterList.vue";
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
  <section class="overview">
    <article v-if="health" class="card">
      <header class="card__header">
        <h2>{{ t("overview.healthTitle") }}</h2>
        <span class="card__meta">
          {{
            t("overview.healthMeta", {
              version: health.version,
              schema: n(health.schema_version, "integer"),
            })
          }}
        </span>
      </header>
      <dl class="facts">
        <div>
          <dt>{{ t("overview.database") }}</dt>
          <dd class="mono">{{ health.database_path }}</dd>
        </div>
        <div>
          <dt>{{ t("overview.uptime") }}</dt>
          <dd>
            {{ t("overview.uptimeValue", { seconds: n(health.uptime_seconds, "decimal1") }) }}
          </dd>
        </div>
      </dl>
      <ul class="components">
        <li v-for="component in components" :key="component.name" :data-component="component.name">
          <span>{{ component.label }}</span>
          <div class="muted">
            <span>{{ component.message }}</span>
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
.overview {
  display: grid;
  gap: 1.25rem;
}
.card {
  border: 1px solid var(--dw-border);
  border-radius: 0.75rem;
  padding: 1.25rem;
  background: var(--dw-surface);
}
.card__header {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  margin-bottom: 1rem;
}
.card__header h2 {
  margin: 0;
  font-size: 1rem;
}
.card__meta {
  color: var(--dw-muted);
  font-size: 0.8rem;
}
.facts {
  display: flex;
  gap: 2rem;
  margin: 0 0 1rem;
}
.facts dt {
  color: var(--dw-muted);
  font-size: 0.75rem;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}
.facts dd {
  margin: 0.25rem 0 0;
}
.components {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 0.5rem;
}
.components li {
  display: flex;
  justify-content: space-between;
  gap: 1rem;
  font-size: 0.85rem;
}
.mono {
  font-family: var(--dw-mono);
  font-size: 0.8rem;
}
.muted {
  color: var(--dw-muted);
}
</style>
