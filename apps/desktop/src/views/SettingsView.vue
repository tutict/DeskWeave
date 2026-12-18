<script setup lang="ts">
import { useI18n } from "vue-i18n";

import PageHeader from "../components/PageHeader.vue";
import ThemeSwitcher from "../components/ThemeSwitcher.vue";
import { isSupportedLocale, LOCALE_LABELS, setLocale, SUPPORTED_LOCALES } from "../i18n";
import type { RuntimeHealth } from "../lib/runtimeClient";

defineProps<{ health: RuntimeHealth | null }>();

const { t, n, locale } = useI18n();

/**
 * Persist the choice and apply it.
 *
 * The option values are locale codes (`zh-CN`/`en-US`); what the user reads is the
 * native name, so the picker is usable even when the current UI language is the
 * one being replaced. The value is re-validated here: a DOM value is untrusted
 * input like any other.
 */
function onLanguageChange(event: Event): void {
  const value = (event.target as HTMLSelectElement).value;
  if (isSupportedLocale(value)) setLocale(value);
}
</script>

<template>
  <section class="settings-page">
    <PageHeader :title="t('settings.title')" :description="t('settings.pageDescription')" />

    <div class="settings">
      <article class="card setting">
        <div class="setting__copy">
          <h2>{{ t("settings.languageTitle") }}</h2>
          <p class="muted">{{ t("settings.languageDescription") }}</p>
        </div>
        <div class="setting__control">
          <label class="field">
            <span class="field__label">{{ t("settings.languageLabel") }}</span>
            <select data-test="locale-select" :value="locale" @change="onLanguageChange">
              <option v-for="code in SUPPORTED_LOCALES" :key="code" :value="code">
                {{ LOCALE_LABELS[code] }}
              </option>
            </select>
          </label>
        </div>
      </article>

      <article class="card setting">
        <div class="setting__copy">
          <h2>{{ t("settings.appearanceTitle") }}</h2>
          <p class="muted">{{ t("settings.appearanceDescription") }}</p>
        </div>
        <div class="setting__control">
          <span class="field__label">{{ t("settings.themeLabel") }}</span>
          <ThemeSwitcher />
        </div>
      </article>

      <article class="card">
        <header class="card__header">
          <h2>{{ t("settings.runtimeTitle") }}</h2>
          <p class="muted">{{ t("settings.runtimeDescription") }}</p>
        </header>
        <dl v-if="health" class="facts">
          <div>
            <dt>{{ t("settings.version") }}</dt>
            <dd class="mono">{{ health.version }}</dd>
          </div>
          <div>
            <dt>{{ t("settings.schemaVersion") }}</dt>
            <dd class="mono">{{ n(health.schema_version, "integer") }}</dd>
          </div>
          <div class="facts__wide">
            <dt>{{ t("settings.database") }}</dt>
            <dd class="mono">{{ health.database_path }}</dd>
          </div>
        </dl>
      </article>
    </div>
  </section>
</template>

<style scoped>
.settings-page {
  display: grid;
  gap: var(--dw-space-6);
}
.settings {
  display: grid;
  gap: var(--dw-space-4);
  max-width: 880px;
}
.card {
  border: 1px solid var(--dw-border);
  border-radius: var(--dw-radius-lg);
  padding: var(--dw-space-5) var(--dw-space-6);
  background: var(--dw-surface);
  box-shadow: var(--dw-shadow-sm);
}
.card h2 {
  margin: 0 0 var(--dw-space-1);
  font-size: var(--dw-text-md);
  font-weight: 600;
  line-height: var(--dw-leading-tight);
  letter-spacing: -0.01em;
}
.card__header .muted {
  margin: 0;
}
.setting {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(240px, 340px);
  gap: var(--dw-space-6);
  align-items: start;
}
.setting__copy .muted {
  margin: 0;
  max-width: 60ch;
}
.setting__control {
  display: flex;
  flex-direction: column;
  gap: var(--dw-space-2);
  align-items: flex-start;
}
.field {
  display: flex;
  flex-direction: column;
  gap: var(--dw-space-2);
  width: 100%;
  max-width: 16rem;
}
.field__label {
  color: var(--dw-muted);
  font-size: var(--dw-text-xs);
  letter-spacing: 0.04em;
}
select {
  width: 100%;
  min-height: 36px;
  padding: 0 10px;
  border: 1px solid var(--dw-control-border);
  border-radius: var(--dw-radius-md);
  background: var(--dw-bg);
  color: var(--dw-text);
  font: inherit;
  font-size: var(--dw-text-sm);
  cursor: pointer;
  transition: border-color var(--dw-duration-fast) var(--dw-ease);
}
select:hover {
  border-color: var(--dw-control-border-hover);
}
select:focus-visible {
  outline: none;
  box-shadow: var(--dw-focus-ring);
}
.facts {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: var(--dw-space-4);
  margin: var(--dw-space-4) 0 0;
  padding-top: var(--dw-space-4);
  border-top: 1px solid var(--dw-border);
}
.facts__wide {
  grid-column: 1 / -1;
}
.facts dt {
  color: var(--dw-muted);
  font-size: var(--dw-text-xs);
  letter-spacing: 0.04em;
}
.facts dd {
  margin: var(--dw-space-1) 0 0;
}
.mono {
  font-family: var(--dw-font-mono);
  font-size: var(--dw-text-sm);
  font-variant-numeric: tabular-nums;
  overflow-wrap: anywhere;
}
.muted {
  color: var(--dw-muted);
  font-size: var(--dw-text-sm);
}
@media (max-width: 920px) {
  .setting {
    grid-template-columns: minmax(0, 1fr);
    gap: var(--dw-space-4);
  }
}
</style>
