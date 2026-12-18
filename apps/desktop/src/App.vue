<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import AppButton from "./components/AppButton.vue";
import AppIcon from "./components/AppIcon.vue";
import ErrorState from "./components/ErrorState.vue";
import LoadingState from "./components/LoadingState.vue";
import StatusBadge from "./components/StatusBadge.vue";
import type { IconName } from "./components/icons";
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
const tabs = computed<readonly { id: TabId; label: string; icon: IconName }[]>(() => [
  { id: "overview", label: t("app.tabs.overview"), icon: "overview" },
  { id: "tasks", label: t("app.tabs.tasks"), icon: "tasks" },
  { id: "references", label: t("app.tabs.references"), icon: "references" },
  { id: "plugins", label: t("app.tabs.plugins"), icon: "plugins" },
  { id: "logs", label: t("app.tabs.logs"), icon: "logs" },
  { id: "settings", label: t("app.tabs.settings"), icon: "settings" },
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

function navigate(tab: TabId): void {
  active.value = tab;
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
        <div class="brand__copy">
          <span class="brand__name">{{ t("app.name") }}</span>
          <p class="brand__tagline">{{ t("app.tagline") }}</p>
        </div>
      </div>
      <div class="topbar__status">
        <span class="topbar__label">{{ t("app.runtime") }}</span>
        <StatusBadge :status="runtimeState" />
        <span class="topbar__via" :title="source">{{
          t("app.via", { source: connectionLabel(source) })
        }}</span>
        <AppButton
          class="refresh"
          variant="secondary"
          size="sm"
          :disabled="refreshing"
          :aria-busy="refreshing ? 'true' : 'false'"
          @click="refreshNow"
        >
          <AppIcon
            name="refresh"
            :size="16"
            class="refresh__icon"
            :class="{ 'refresh__icon--spinning': refreshing }"
          />
          <span>{{ refreshing ? t("common.refreshing") : t("common.refresh") }}</span>
        </AppButton>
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
          :title="tab.label"
          :aria-current="active === tab.id ? 'page' : undefined"
          @click="active = tab.id"
        >
          <AppIcon :name="tab.icon" :size="20" class="nav-item__icon" />
          <span class="nav-item__label">{{ tab.label }}</span>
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
          <TasksView
            v-else-if="active === 'tasks'"
            :tasks="tasks"
            :refreshing="refreshing"
            @navigate="navigate"
          />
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
  height: 100vh;
  overflow: hidden;
}
.topbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--dw-space-4);
  flex: none;
  padding: var(--dw-space-3) var(--dw-space-6);
  border-bottom: 1px solid var(--dw-border);
  background: var(--dw-surface);
}
.brand {
  display: flex;
  align-items: center;
  gap: var(--dw-space-3);
  min-width: 0;
}
.brand__mark {
  display: block;
  flex: 0 0 auto;
  width: 32px;
  height: 32px;
}
.brand__copy {
  display: grid;
  gap: 1px;
  min-width: 0;
}
.brand__name {
  font-size: var(--dw-text-md);
  font-weight: 600;
  line-height: var(--dw-leading-tight);
  letter-spacing: -0.01em;
  color: var(--dw-text);
}
.brand__tagline {
  margin: 0;
  color: var(--dw-muted);
  font-size: var(--dw-text-xs);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.topbar__status {
  display: flex;
  align-items: center;
  gap: var(--dw-space-2);
  min-width: 0;
  font-size: var(--dw-text-sm);
  flex-wrap: wrap;
  justify-content: flex-end;
}
.topbar__label {
  color: var(--dw-muted);
  font-size: var(--dw-text-xs);
}
.topbar__via {
  color: var(--dw-muted);
  font-size: var(--dw-text-xs);
  white-space: nowrap;
}
.refresh__icon--spinning {
  animation: refresh-spin 1s linear infinite;
}
@keyframes refresh-spin {
  to {
    transform: rotate(360deg);
  }
}
.body {
  display: grid;
  grid-template-columns: 216px minmax(0, 1fr);
  flex: 1;
  min-height: 0;
}
.sidebar {
  display: flex;
  flex-direction: column;
  gap: var(--dw-space-1);
  padding: var(--dw-space-3);
  border-right: 1px solid var(--dw-border);
  background: var(--dw-surface);
  overflow-y: auto;
}
.nav-item {
  position: relative;
  display: flex;
  align-items: center;
  gap: var(--dw-space-3);
  width: 100%;
  min-height: 36px;
  padding: 0 var(--dw-space-3);
  border: none;
  border-radius: var(--dw-radius-md);
  background: transparent;
  color: var(--dw-muted);
  font: inherit;
  font-size: var(--dw-text-base);
  text-align: left;
  cursor: pointer;
  transition:
    background-color var(--dw-duration-fast) var(--dw-ease),
    color var(--dw-duration-fast) var(--dw-ease);
}
.nav-item:hover {
  background: var(--dw-surface-hover);
  color: var(--dw-text);
}
.nav-item:focus-visible {
  outline: none;
  box-shadow: var(--dw-focus-ring);
}
.nav-item--active {
  background: var(--dw-surface-raised);
  color: var(--dw-text);
  font-weight: 600;
}
.nav-item--active::before {
  content: "";
  position: absolute;
  left: 0;
  top: 8px;
  bottom: 8px;
  width: 2px;
  border-radius: var(--dw-radius-pill);
  background: var(--dw-accent);
}
.nav-item--active .nav-item__icon {
  color: var(--dw-accent-text);
}
.nav-item__icon {
  flex: none;
  color: var(--dw-muted);
}
.nav-item:hover .nav-item__icon {
  color: var(--dw-text);
}
.nav-item--active:hover .nav-item__icon {
  color: var(--dw-accent-text);
}
.content {
  min-width: 0;
  padding: var(--dw-space-6) var(--dw-space-8);
  overflow: auto;
}
.content > * {
  width: 100%;
  max-width: 1180px;
  margin: 0 auto;
  animation: page-in var(--dw-duration-base) var(--dw-ease);
}
.content > .tasks-page {
  max-width: 1360px;
}
@keyframes page-in {
  from {
    opacity: 0;
    transform: translateY(2px);
  }
  to {
    opacity: 1;
    transform: none;
  }
}
@media (max-width: 1120px) {
  .content {
    padding: var(--dw-space-5);
  }
}
@media (max-width: 920px) {
  .topbar {
    padding: var(--dw-space-3) var(--dw-space-4);
    flex-wrap: wrap;
  }
  .body {
    grid-template-columns: 64px minmax(0, 1fr);
  }
  .sidebar {
    padding: var(--dw-space-3) var(--dw-space-2);
    align-items: center;
  }
  .nav-item {
    justify-content: center;
    width: 40px;
    height: 40px;
    min-height: 40px;
    padding: 0;
  }
  .nav-item__label {
    position: absolute;
    width: 1px;
    height: 1px;
    margin: -1px;
    overflow: hidden;
    clip: rect(0, 0, 0, 0);
    white-space: nowrap;
  }
  .content {
    padding: var(--dw-space-4);
  }
}
</style>
