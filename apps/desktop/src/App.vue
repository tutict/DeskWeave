<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import ErrorState from "./components/ErrorState.vue";
import LoadingState from "./components/LoadingState.vue";
import StatusBadge from "./components/StatusBadge.vue";
import { appErrorDetails, appErrorMessage } from "./i18n/errors";
import { connectionLabel } from "./i18n/presentation";
import { connectionSource } from "./lib/runtimeClient";
import { useRuntime } from "./lib/useRuntime";
import LogsView from "./views/LogsView.vue";
import OverviewView from "./views/OverviewView.vue";
import ReferencesView from "./views/ReferencesView.vue";
import PluginsView from "./views/PluginsView.vue";
import SettingsView from "./views/SettingsView.vue";
import TasksView from "./views/TasksView.vue";

type TabId = "overview" | "tasks" | "references" | "plugins" | "logs" | "settings";

const logoUrl = `${import.meta.env.BASE_URL}logo.svg`;
const { t } = useI18n();

/**
 * Labels are resolved inside a `computed`, not once at setup: `t()` reads the
 * locale, so a language switch relabels the navigation without a remount, and the
 * keys stay literal (checked at compile time) instead of being built by hand.
 */
const tabs = computed<readonly { id: TabId; label: string }[]>(() => [
  { id: "overview", label: t("app.tabs.overview") },
  { id: "tasks", label: t("app.tabs.tasks") },
  { id: "references", label: t("app.tabs.references") },
  { id: "plugins", label: t("app.tabs.plugins") },
  { id: "logs", label: t("app.tabs.logs") },
  { id: "settings", label: t("app.tabs.settings") },
]);

/** The only tabs fed by `useRuntime`; the others load their own data on mount. */
const AUTO_REFRESH_MS = 2000;

function isRuntimeTab(tab: TabId): boolean {
  return tab === "overview" || tab === "tasks";
}

function isActiveStatus(status: string): boolean {
  return status === "running" || status === "pending";
}

const active = ref<TabId>("overview");
const { state, refreshing, error, health, adapters, tasks, refresh } = useRuntime();
const source = connectionSource();

const runtimeState = computed(() => health.value?.state ?? "unknown");
const hasActiveTask = computed(() => tasks.value.some((task) => isActiveStatus(task.status)));

let pollTimer: ReturnType<typeof setInterval> | null = null;

function stopPolling(): void {
  if (pollTimer !== null) {
    clearInterval(pollTimer);
    pollTimer = null;
  }
}

/** Poll while the visible screen shows in-flight work so statuses settle on their own. */
function syncPolling(): void {
  if (isRuntimeTab(active.value) && hasActiveTask.value) {
    if (pollTimer === null) {
      pollTimer = setInterval(() => {
        void refresh({ background: true });
      }, AUTO_REFRESH_MS);
    }
  } else {
    stopPolling();
  }
}

/** Re-read without blanking the screen when it already shows data. */
function refreshInBackground(): void {
  void refresh({ background: state.value === "ready" });
}

function refreshNow(): void {
  if (refreshing.value) return;
  refreshInBackground();
}

function refreshWhenVisible(): void {
  if (document.visibilityState === "hidden" || !isRuntimeTab(active.value)) return;
  if (refreshing.value) return;
  refreshInBackground();
}

watch(active, (tab) => {
  // Views remount on tab switch; re-read here so Overview and Tasks show the
  // latest runtime state instead of the snapshot taken when the app started.
  if (isRuntimeTab(tab) && !(state.value === "loading" && refreshing.value)) {
    refreshInBackground();
  }
  syncPolling();
});

watch(hasActiveTask, syncPolling);

onMounted(() => {
  void refresh();
  window.addEventListener("focus", refreshWhenVisible);
  document.addEventListener("visibilitychange", refreshWhenVisible);
});

onBeforeUnmount(() => {
  stopPolling();
  window.removeEventListener("focus", refreshWhenVisible);
  document.removeEventListener("visibilitychange", refreshWhenVisible);
});
</script>

<template>
  <div class="shell">
    <header class="topbar">
      <div class="brand">
        <img class="brand__mark" :src="logoUrl" alt="" width="36" height="36" />
        <div>
          <h1>DeskWeave</h1>
          <p class="brand__tagline">{{ t("app.tagline") }}</p>
        </div>
      </div>
      <div class="topbar__status">
        <span class="muted">{{ t("app.runtime") }}</span>
        <StatusBadge :status="runtimeState" />
        <span class="muted" :title="source">{{
          t("app.via", { source: connectionLabel(source) })
        }}</span>
        <button
          type="button"
          class="refresh"
          :disabled="refreshing"
          :aria-busy="refreshing"
          @click="refreshNow"
        >
          {{ refreshing ? t("common.refreshing") : t("common.refresh") }}
        </button>
      </div>
    </header>

    <div class="body">
      <nav class="sidebar" :aria-label="t('app.sections')">
        <button
          v-for="tab in tabs"
          :key="tab.id"
          type="button"
          class="nav-item"
          :class="{ 'nav-item--active': active === tab.id }"
          @click="active = tab.id"
        >
          {{ tab.label }}
        </button>
      </nav>

      <main class="content">
        <SettingsView v-if="active === 'settings'" :health="health" />
        <LoadingState v-else-if="state === 'loading'" :message="t('app.contactingRuntime')" />
        <ErrorState
          v-else-if="state === 'error'"
          :title="t('app.runtimeUnavailable')"
          :message="appErrorMessage(error)"
          :detail="appErrorDetails(error)"
          @retry="refresh"
        />
        <template v-else>
          <OverviewView v-if="active === 'overview'" :health="health" :adapters="adapters" />
          <TasksView v-else-if="active === 'tasks'" :tasks="tasks" />
          <ReferencesView v-else-if="active === 'references'" />
          <PluginsView v-else-if="active === 'plugins'" />
          <LogsView v-else-if="active === 'logs'" />
        </template>
      </main>
    </div>
  </div>
</template>

<style scoped>
.shell {
  display: flex;
  flex-direction: column;
  min-height: 100vh;
}
.topbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  padding: 1rem 1.5rem;
  border-bottom: 1px solid var(--dw-border);
  background: var(--dw-surface);
}
.brand {
  display: flex;
  align-items: center;
  gap: 0.75rem;
}
.brand__mark {
  display: block;
  flex: 0 0 auto;
  width: 2.25rem;
  height: 2.25rem;
}
.brand h1 {
  margin: 0;
  font-size: 1.05rem;
}
.brand__tagline {
  margin: 0;
  color: var(--dw-muted);
  font-size: 0.75rem;
}
.topbar__status {
  display: flex;
  align-items: center;
  gap: 0.6rem;
  font-size: 0.8rem;
}
.refresh {
  border: 1px solid var(--dw-border);
  background: transparent;
  color: var(--dw-text);
  padding: 0.35rem 0.9rem;
  border-radius: 0.375rem;
  cursor: pointer;
}
.refresh:disabled {
  opacity: 0.5;
  cursor: progress;
}
.body {
  display: grid;
  grid-template-columns: 200px 1fr;
  flex: 1;
}
.sidebar {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
  padding: 1rem;
  border-right: 1px solid var(--dw-border);
}
.nav-item {
  text-align: left;
  border: none;
  background: transparent;
  color: var(--dw-muted);
  padding: 0.5rem 0.75rem;
  border-radius: 0.375rem;
  cursor: pointer;
  font-size: 0.9rem;
}
.nav-item:hover {
  background: var(--dw-surface);
  color: var(--dw-text);
}
.nav-item--active {
  background: var(--dw-surface);
  color: var(--dw-text);
  font-weight: 600;
}
.content {
  padding: 1.5rem;
  overflow: auto;
}
.muted {
  color: var(--dw-muted);
}
</style>
