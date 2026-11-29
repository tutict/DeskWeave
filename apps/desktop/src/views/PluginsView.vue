<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import ErrorState from "../components/ErrorState.vue";
import EmptyState from "../components/EmptyState.vue";
import LoadingState from "../components/LoadingState.vue";
import TechnicalDetails from "../components/TechnicalDetails.vue";
import { appErrorDetails, appErrorMessage, toAppError, type AppError } from "../i18n/errors";
import { pluginStateLabel } from "../i18n";
import {
  activatePlugin,
  approvePlugin,
  fetchPlugins,
  importPlugin,
  revokePlugin,
  uninstallPlugin,
  connectionSource,
  type PluginView,
} from "../lib/runtimeClient";

const { t } = useI18n();
const state = ref<"loading" | "ready" | "error">("loading");
const error = ref<AppError | null>(null);
const plugins = ref<PluginView[]>([]);
const busy = ref<string | null>(null);
const desktopAvailable = connectionSource() === "tauri";

const refresh = async (): Promise<void> => {
  state.value = "loading";
  error.value = null;
  try {
    const response = await fetchPlugins();
    plugins.value = response.plugins;
    state.value = "ready";
  } catch (caught) {
    error.value = toAppError(caught);
    state.value = "error";
  }
};

onMounted(() => void refresh());

async function importSelected(): Promise<void> {
  if (!desktopAvailable) return;
  busy.value = "import";
  error.value = null;
  try {
    const response = await importPlugin(t("plugins.dialogTitle"));
    if (response) replace(response.plugin);
  } catch (caught) {
    error.value = toAppError(caught);
  } finally {
    busy.value = null;
  }
}

function approved(plugin: PluginView, capability: string): boolean {
  return plugin.approved_capabilities.includes(capability);
}

const selectedCapabilities = (plugin: PluginView): string[] =>
  plugin.requested_capabilities.filter((capability) => approved(plugin, capability));

async function saveApproval(plugin: PluginView): Promise<void> {
  busy.value = plugin.plugin_id;
  try {
    const response = await approvePlugin(plugin.plugin_id, selectedCapabilities(plugin));
    replace(response.plugin);
  } catch (caught) {
    error.value = toAppError(caught);
  } finally {
    busy.value = null;
  }
}

function toggleCapability(plugin: PluginView, capability: string): void {
  const current = new Set(plugin.approved_capabilities);
  if (current.has(capability)) current.delete(capability);
  else current.add(capability);
  plugin.approved_capabilities = plugin.requested_capabilities.filter((item) => current.has(item));
}

async function activate(plugin: PluginView): Promise<void> {
  busy.value = plugin.plugin_id;
  try {
    const response = await activatePlugin(plugin.plugin_id);
    replace(response.plugin);
  } catch (caught) {
    error.value = toAppError(caught);
  } finally {
    busy.value = null;
  }
}

async function revoke(plugin: PluginView): Promise<void> {
  busy.value = plugin.plugin_id;
  try {
    const response = await revokePlugin(plugin.plugin_id);
    replace(response.plugin);
  } catch (caught) {
    error.value = toAppError(caught);
  } finally {
    busy.value = null;
  }
}

async function uninstall(plugin: PluginView): Promise<void> {
  busy.value = plugin.plugin_id;
  try {
    await uninstallPlugin(plugin.plugin_id);
    plugins.value = plugins.value.filter((item) => item.plugin_id !== plugin.plugin_id);
  } catch (caught) {
    error.value = toAppError(caught);
  } finally {
    busy.value = null;
  }
}

function replace(plugin: PluginView): void {
  const index = plugins.value.findIndex((item) => item.plugin_id === plugin.plugin_id);
  if (index >= 0) plugins.value[index] = plugin;
  else plugins.value.unshift(plugin);
}

const hasPlugins = computed(() => plugins.value.length > 0);
</script>

<template>
  <section class="plugins">
    <header class="intro">
      <h2>{{ t("plugins.title") }}</h2>
      <p>{{ t("plugins.description") }}</p>
    </header>

    <div class="import">
      <div class="import__copy">
        <strong>{{ t("plugins.importLabel") }}</strong>
        <span>{{ t("plugins.importPlaceholder") }}</span>
      </div>
      <button
        type="button"
        class="primary"
        :disabled="busy === 'import' || !desktopAvailable"
        @click="importSelected"
      >
        {{ busy === "import" ? t("plugins.importing") : t("plugins.chooseFolder") }}
      </button>
      <p v-if="!desktopAvailable" class="muted">{{ t("plugins.desktopOnly") }}</p>
    </div>

    <div v-if="error && state !== 'error'" class="error" role="alert">
      <span>{{ appErrorMessage(error) }}</span>
      <TechnicalDetails :detail="appErrorDetails(error)" />
    </div>
    <LoadingState v-if="state === 'loading'" :message="t('plugins.loading')" />
    <ErrorState
      v-else-if="state === 'error'"
      :message="appErrorMessage(error)"
      :detail="appErrorDetails(error)"
      @retry="refresh"
    />
    <EmptyState
      v-else-if="!hasPlugins"
      :title="t('plugins.emptyTitle')"
      :description="t('plugins.emptyDescription')"
    />

    <div v-else class="list">
      <article v-for="plugin in plugins" :key="plugin.plugin_id" class="plugin">
        <header class="plugin__header">
          <div>
            <h3>{{ plugin.name }}</h3>
            <p class="muted">{{ plugin.description }}</p>
          </div>
          <span class="state">{{ pluginStateLabel(plugin.state) }}</span>
        </header>

        <dl class="facts">
          <div>
            <dt>{{ t("plugins.id") }}</dt>
            <dd class="mono">{{ plugin.plugin_id }}</dd>
          </div>
          <div>
            <dt>{{ t("plugins.version") }}</dt>
            <dd class="mono">{{ plugin.version }}</dd>
          </div>
          <div>
            <dt>{{ t("plugins.hash") }}</dt>
            <dd class="mono">{{ plugin.sha256?.slice(0, 12) ?? "—" }}</dd>
          </div>
        </dl>

        <p class="notice">{{ t("plugins.publisherNotice") }}</p>

        <fieldset v-if="plugin.requested_capabilities.length" class="capabilities">
          <legend>{{ t("plugins.requested") }}</legend>
          <label
            v-for="capability in plugin.requested_capabilities"
            :key="capability"
            class="capability"
          >
            <input
              type="checkbox"
              :checked="approved(plugin, capability)"
              :disabled="
                busy === plugin.plugin_id || !plugin.capability_catalog[capability]?.available
              "
              @change="toggleCapability(plugin, capability)"
            />
            <span>
              <strong>{{ capability }}</strong>
              <small>{{ plugin.capability_catalog[capability]?.description }}</small>
            </span>
          </label>
        </fieldset>

        <div class="actions">
          <button :disabled="busy === plugin.plugin_id" @click="saveApproval(plugin)">
            {{ t("plugins.saveApproval") }}
          </button>
          <button
            class="primary"
            :disabled="busy === plugin.plugin_id || !plugin.approval_in_force"
            @click="activate(plugin)"
          >
            {{ t("plugins.activate") }}
          </button>
          <button
            :disabled="busy === plugin.plugin_id || !plugin.active_this_session"
            @click="revoke(plugin)"
          >
            {{ t("plugins.revoke") }}
          </button>
          <button
            class="danger"
            :disabled="busy === plugin.plugin_id || plugin.active_this_session"
            @click="uninstall(plugin)"
          >
            {{ t("plugins.uninstall") }}
          </button>
        </div>
      </article>
    </div>
  </section>
</template>

<style scoped>
.plugins {
  display: flex;
  flex-direction: column;
  gap: 1rem;
}
.intro h2 {
  margin: 0 0 0.35rem;
  font-size: 1.1rem;
}
.intro p {
  margin: 0;
  color: var(--dw-muted);
  max-width: 70ch;
}
.import {
  display: flex;
  align-items: center;
  gap: 0.6rem;
  flex-wrap: wrap;
  padding: 0.9rem;
  border: 1px solid var(--dw-border);
  border-radius: 0.5rem;
  background: var(--dw-surface);
}
.import__copy {
  display: grid;
  flex: 1 1 20rem;
  gap: 0.25rem;
}
.import__copy span,
.import > p {
  color: var(--dw-muted);
  font-size: 0.8rem;
}
.import > p {
  flex-basis: 100%;
  margin: 0;
}
button {
  border: 1px solid var(--dw-border);
  border-radius: 0.375rem;
  background: transparent;
  color: var(--dw-text);
  padding: 0.5rem 0.8rem;
  cursor: pointer;
}
button:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}
.primary {
  background: var(--dw-accent);
  border-color: var(--dw-accent);
  color: white;
}
.danger {
  color: var(--dw-danger);
  border-color: var(--dw-danger);
}
.error {
  padding: 0.6rem 0.75rem;
  border: 1px solid var(--dw-danger);
  border-radius: 0.375rem;
  color: var(--dw-danger);
  background: color-mix(in srgb, var(--dw-danger) 8%, transparent);
}
.list {
  display: grid;
  gap: 0.9rem;
}
.plugin {
  padding: 1rem;
  border: 1px solid var(--dw-border);
  border-radius: 0.5rem;
  background: var(--dw-surface);
}
.plugin__header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 1rem;
}
.plugin h3 {
  margin: 0;
  font-size: 1rem;
}
.muted {
  margin: 0.25rem 0 0;
  color: var(--dw-muted);
}
.state {
  padding: 0.15rem 0.5rem;
  border: 1px solid var(--dw-border);
  border-radius: 999px;
  color: var(--dw-muted);
  font-size: 0.75rem;
}
.facts {
  display: flex;
  gap: 1.1rem;
  flex-wrap: wrap;
  margin: 0.9rem 0;
}
.facts dt {
  color: var(--dw-muted);
  font-size: 0.7rem;
  text-transform: uppercase;
}
.facts dd {
  margin: 0.2rem 0 0;
}
.mono {
  font-family: var(--dw-mono);
  font-size: 0.78rem;
}
.notice {
  margin: 0;
  color: var(--dw-warn);
  font-size: 0.8rem;
}
.capabilities {
  display: grid;
  gap: 0.5rem;
  margin: 0.9rem 0;
  padding: 0.7rem;
  border: 1px solid var(--dw-border);
}
.capabilities legend {
  padding: 0 0.3rem;
  color: var(--dw-muted);
  font-size: 0.75rem;
  text-transform: uppercase;
}
.capability {
  display: flex;
  gap: 0.5rem;
  align-items: flex-start;
}
.capability span {
  display: grid;
  gap: 0.15rem;
}
.capability small {
  color: var(--dw-muted);
}
.actions {
  display: flex;
  gap: 0.5rem;
  flex-wrap: wrap;
}
</style>
