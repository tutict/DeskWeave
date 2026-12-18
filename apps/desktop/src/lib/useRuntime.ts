import { ref, shallowRef } from "vue";

import { toAppError, type AppError } from "../i18n/errors";
import {
  fetchAdapters,
  fetchHealth,
  fetchTasks,
  type AdapterDescriptor,
  type RuntimeHealth,
  type TaskRecord,
} from "./runtimeClient";

export type LoadState = "loading" | "ready" | "error";

export interface RefreshOptions {
  /**
   * Re-read without blanking a screen that already has content (a tab switch, a
   * window refocus, an auto-refresh tick). Failures still surface as a
   * structured error; only the loading placeholder is skipped.
   */
  background?: boolean;
}

/**
 * Loads real runtime state and exposes explicit loading/error states.
 *
 * The failure is kept structured (kind + code + detail) rather than as a string so
 * the view can render it in the active language, including after a language
 * switch that happens while the error is on screen.
 */
export function useRuntime() {
  const state = ref<LoadState>("loading");
  const refreshing = ref(false);
  const error = ref<AppError | null>(null);
  const health = shallowRef<RuntimeHealth | null>(null);
  const adapters = shallowRef<AdapterDescriptor[]>([]);
  const tasks = shallowRef<TaskRecord[]>([]);

  // Only the newest request may publish its result: a slow earlier response must
  // never overwrite a newer one (e.g. a poll overlapping a tab-switch refresh).
  let latestRequest = 0;

  async function refresh(options: RefreshOptions = {}): Promise<void> {
    const requestId = ++latestRequest;
    refreshing.value = true;
    if (!options.background) state.value = "loading";
    error.value = null;
    try {
      const [healthResult, adaptersResult, tasksResult] = await Promise.all([
        fetchHealth(),
        fetchAdapters(),
        fetchTasks(),
      ]);
      if (requestId !== latestRequest) return;
      health.value = healthResult;
      adapters.value = adaptersResult.adapters;
      tasks.value = tasksResult.tasks;
      state.value = "ready";
    } catch (caught) {
      if (requestId !== latestRequest) return;
      error.value = toAppError(caught);
      state.value = "error";
    } finally {
      if (requestId === latestRequest) refreshing.value = false;
    }
  }

  return { state, refreshing, error, health, adapters, tasks, refresh };
}
