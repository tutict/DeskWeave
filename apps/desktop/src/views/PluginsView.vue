<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import AppButton from "../components/AppButton.vue";
import EmptyState from "../components/EmptyState.vue";
import ErrorState from "../components/ErrorState.vue";
import LoadingState from "../components/LoadingState.vue";
import NoticeBanner from "../components/NoticeBanner.vue";
import PageHeader from "../components/PageHeader.vue";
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
  <section class="page plugins-page">
    <PageHeader :title="t('plugins.title')" :description="t('plugins.description')" />

    <div class="import">
      <div class="import__copy">
        <strong>{{ t("plugins.importLabel") }}</strong>
        <span>{{ t("plugins.importPlaceholder") }}</span>
      </div>
      <AppButton
        variant="primary"
        :loading="busy === 'import'"
        :disabled="!desktopAvailable"
        @click="importSelected"
      >
        {{ busy === "import" ? t("plugins.importing") : t("plugins.chooseFolder") }}
      </AppButton>
      <p v-if="!desktopAvailable" class="muted import__note">{{ t("plugins.desktopOnly") }}</p>
    </div>

    <NoticeBanner v-if="error && state !== 'error'" tone="error" class="error" role="alert">
      <span>{{ appErrorMessage(error) }}</span>
      <TechnicalDetails :detail="appErrorDetails(error)" />
    </NoticeBanner>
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
      icon="plugins"
      :heading-level="2"
    />

    <div v-else class="list">
      <article v-for="plugin in plugins" :key="plugin.plugin_id" class="plugin">
        <header class="plugin__header">
          <div class="plugin__identity">
            <h3>{{ plugin.name }}</h3>
            <p class="muted">{{ plugin.description }}</p>
          </div>
          <span class="plugin-state">{{ pluginStateLabel(plugin.state) }}</span>
        </header>

        <dl class="facts">
          <div>
            <dt>{{ t("plugins.id") }}</dt>
            <dd class="dw-mono">{{ plugin.plugin_id }}</dd>
          </div>
          <div>
            <dt>{{ t("plugins.version") }}</dt>
            <dd class="dw-mono">{{ plugin.version }}</dd>
          </div>
          <div>
            <dt>{{ t("plugins.hash") }}</dt>
            <dd class="dw-mono">{{ plugin.sha256?.slice(0, 12) ?? "—" }}</dd>
          </div>
        </dl>

        <NoticeBanner tone="warning" class="notice">{{
          t("plugins.publisherNotice")
        }}</NoticeBanner>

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
            <span class="capability__copy">
              <strong>{{ capability }}</strong>
              <small>{{ plugin.capability_catalog[capability]?.description }}</small>
            </span>
          </label>
        </fieldset>

        <p v-if="!plugin.approval_in_force" class="actions__hint">
          {{ t("plugins.activateUnavailable") }}
        </p>

        <div class="actions">
          <div class="actions__secondary">
            <AppButton
              size="sm"
              :disabled="busy === plugin.plugin_id"
              @click="saveApproval(plugin)"
            >
              {{ t("plugins.saveApproval") }}
            </AppButton>
            <AppButton
              size="sm"
              :disabled="busy === plugin.plugin_id || !plugin.active_this_session"
              @click="revoke(plugin)"
            >
              {{ t("plugins.revoke") }}
            </AppButton>
          </div>
          <div class="actions__primary">
            <AppButton
              variant="primary"
              size="sm"
              :disabled="busy === plugin.plugin_id || !plugin.approval_in_force"
              @click="activate(plugin)"
            >
              {{ t("plugins.activate") }}
            </AppButton>
            <span class="actions__divider" aria-hidden="true"></span>
            <AppButton
              variant="danger"
              size="sm"
              class="danger"
              :disabled="busy === plugin.plugin_id || plugin.active_this_session"
              @click="uninstall(plugin)"
            >
              {{ t("plugins.uninstall") }}
            </AppButton>
          </div>
        </div>
      </article>
    </div>
  </section>
</template>

<style scoped>
.plugins-page {
  display: grid;
  gap: var(--dw-space-5);
}
.import {
  display: flex;
  align-items: center;
  gap: var(--dw-space-4);
  flex-wrap: wrap;
  padding: var(--dw-space-4) var(--dw-space-5);
  border: 1px solid var(--dw-border);
  border-radius: var(--dw-radius-lg);
  background: var(--dw-surface);
  box-shadow: var(--dw-shadow-sm);
}
.import__copy {
  display: grid;
  flex: 1 1 20rem;
  gap: 2px;
  min-width: 0;
}
.import__copy strong {
  font-size: var(--dw-text-base);
  font-weight: 600;
}
.import__copy span,
.import__note {
  color: var(--dw-muted);
  font-size: var(--dw-text-sm);
}
.import__note {
  flex-basis: 100%;
  margin: 0;
}
.list {
  display: grid;
  gap: var(--dw-space-4);
}
.plugin {
  padding: var(--dw-space-5) var(--dw-space-6);
  border: 1px solid var(--dw-border);
  border-radius: var(--dw-radius-lg);
  background: var(--dw-surface);
  box-shadow: var(--dw-shadow-sm);
}
.plugin__header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--dw-space-4);
}
.plugin__identity {
  min-width: 0;
}
.plugin h3 {
  margin: 0;
  font-size: var(--dw-text-md);
  font-weight: 600;
  line-height: var(--dw-leading-tight);
  letter-spacing: -0.01em;
}
.plugin__identity .muted {
  margin: var(--dw-space-1) 0 0;
  color: var(--dw-muted);
  font-size: var(--dw-text-sm);
}
.plugin-state {
  flex: none;
  padding: 2px 9px;
  border: 1px solid var(--dw-border);
  border-radius: var(--dw-radius-pill);
  background: var(--dw-surface-raised);
  color: var(--dw-muted);
  font-size: var(--dw-text-xs);
  font-weight: 600;
  white-space: nowrap;
}
.facts {
  display: flex;
  gap: var(--dw-space-5);
  flex-wrap: wrap;
  margin: var(--dw-space-4) 0;
  padding: var(--dw-space-3) var(--dw-space-4);
  border: 1px solid var(--dw-border);
  border-radius: var(--dw-radius-md);
  background: var(--dw-surface-raised);
}
.facts dt {
  color: var(--dw-muted);
  font-size: var(--dw-text-xs);
  letter-spacing: 0.04em;
}
.facts dd {
  margin: var(--dw-space-1) 0 0;
  font-size: var(--dw-text-sm);
}
.notice {
  margin-bottom: var(--dw-space-4);
}
.capabilities {
  display: grid;
  gap: var(--dw-space-2);
  margin: 0 0 var(--dw-space-4);
  padding: var(--dw-space-3) var(--dw-space-4);
  border: 1px solid var(--dw-border);
  border-radius: var(--dw-radius-md);
}
.capabilities legend {
  padding: 0 var(--dw-space-1);
  color: var(--dw-muted);
  font-size: var(--dw-text-xs);
  letter-spacing: 0.04em;
}
.capability {
  display: flex;
  gap: var(--dw-space-2);
  align-items: flex-start;
  cursor: pointer;
}
.capability input {
  margin-top: 3px;
  accent-color: var(--dw-accent);
}
.capability__copy {
  display: grid;
  gap: 2px;
  font-size: var(--dw-text-sm);
}
.capability__copy small {
  color: var(--dw-muted);
  font-size: var(--dw-text-xs);
}
.actions__hint {
  margin: 0 0 var(--dw-space-2);
  color: var(--dw-muted);
  font-size: var(--dw-text-xs);
}
.actions {
  display: flex;
  align-items: center;
  gap: var(--dw-space-3);
  flex-wrap: wrap;
  padding-top: var(--dw-space-4);
  border-top: 1px solid var(--dw-border);
}
.actions__secondary {
  display: flex;
  gap: var(--dw-space-2);
  flex-wrap: wrap;
}
.actions__primary {
  display: flex;
  align-items: center;
  gap: var(--dw-space-2);
  margin-left: auto;
  flex-wrap: wrap;
}
.actions__divider {
  width: 1px;
  height: 20px;
  background: var(--dw-border-strong);
}
@media (max-width: 920px) {
  .actions__primary {
    margin-left: 0;
  }
}
</style>
