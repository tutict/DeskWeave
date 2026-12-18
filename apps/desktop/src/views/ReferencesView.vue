<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import AppButton from "../components/AppButton.vue";
import AppIcon from "../components/AppIcon.vue";
import EmptyState from "../components/EmptyState.vue";
import ErrorState from "../components/ErrorState.vue";
import LoadingState from "../components/LoadingState.vue";
import NoticeBanner from "../components/NoticeBanner.vue";
import PageHeader from "../components/PageHeader.vue";
import ReferenceCard from "../components/ReferenceCard.vue";
import StatusBadge from "../components/StatusBadge.vue";
import TechnicalDetails from "../components/TechnicalDetails.vue";
import { formatBytes, formatEventTime, formatList } from "../i18n";
import { appErrorDetails, appErrorMessage, taskErrorText } from "../i18n/errors";
import { recoveryActionLabel, taskName } from "../i18n/presentation";
import type { ArtifactView, CandidateFailure, TaskView } from "../lib/runtimeClient";
import { DEFAULT_LIMIT, useReferences } from "../lib/useReferences";

const { t, n } = useI18n();

const {
  state,
  error,
  offline,
  views,
  submitting,
  busyTaskId,
  previews,
  previewErrors,
  loadingPreviews,
  openErrors,
  openingTaskId,
  refresh,
  start,
  toggle,
  selected,
  isSelected,
  confirm,
  cancel,
  loadPreview,
  openProduced,
} = useReferences();

const query = ref("");
const queryInput = ref<HTMLInputElement | null>(null);
const MIN_LIMIT = 1;
const MAX_LIMIT = 20;
const limit = ref<number | string>(DEFAULT_LIMIT);
const planeNames = reactive<Record<string, string>>({});

const validLimit = computed(
  () =>
    typeof limit.value === "number" &&
    Number.isInteger(limit.value) &&
    limit.value >= MIN_LIMIT &&
    limit.value <= MAX_LIMIT,
);
const limitError = computed(() =>
  validLimit.value
    ? null
    : t("references.limitInvalid", {
        min: n(MIN_LIMIT, "integer"),
        max: n(MAX_LIMIT, "integer"),
      }),
);
const canSubmit = computed(
  () => query.value.trim().length > 0 && validLimit.value && !submitting.value,
);

onMounted(() => void refresh());

// Previews are loaded for every card that is on screen, including the ones kept
// after a confirmation (that is how a reloaded task still shows its images).
watch(
  views,
  (current) => {
    for (const view of current) {
      if (!showsCandidates(view)) continue;
      for (const artifact of imageCandidatesOf(view)) {
        void loadPreview(artifact.artifact_id);
      }
    }
  },
  { immediate: true },
);

async function submit(): Promise<void> {
  if (!canSubmit.value || typeof limit.value !== "number") return;
  await start(query.value, limit.value);
}

function focusSearch(): void {
  queryInput.value?.focus();
}

function queryOf(view: TaskView): string {
  const value = view.task.result?.query;
  return typeof value === "string" ? value : taskName(view.task);
}

function failuresOf(view: TaskView): CandidateFailure[] {
  const value = view.task.result?.failures;
  return Array.isArray(value) ? (value as CandidateFailure[]) : [];
}

function executionOf(view: TaskView): Record<string, unknown> | null {
  const value = view.task.result?.execution;
  return value && typeof value === "object" ? (value as Record<string, unknown>) : null;
}

function planeOf(view: TaskView): { name?: string; image_count?: number } {
  const execution = executionOf(view);
  const plane = execution?.plane;
  return plane && typeof plane === "object"
    ? (plane as { name?: string; image_count?: number })
    : {};
}

function blendArtifactOf(view: TaskView): string | null {
  const execution = executionOf(view);
  const value = execution?.blend_artifact_id;
  return typeof value === "string" ? value : null;
}

/** The registered artifact behind ``blend_artifact_id``, or null when it is gone. */
function blendFileOf(view: TaskView): ArtifactView | null {
  const id = blendArtifactOf(view);
  if (!id) return null;
  return view.artifacts.find((artifact) => artifact.artifact_id === id) ?? null;
}

/** Reported when Blender wrote the file but the store refused to address it. */
function blendWarningOf(view: TaskView): string | null {
  const execution = executionOf(view);
  const value = execution?.blend_artifact_error;
  return typeof value === "string" ? value : null;
}

function objectNamesOf(view: TaskView): string[] {
  const plane = executionOf(view)?.plane;
  if (!plane || typeof plane !== "object") return [];
  const objects = (plane as { objects?: unknown }).objects;
  return Array.isArray(objects)
    ? objects.filter((name): name is string => typeof name === "string")
    : [];
}

/** A captured preview failure, rendered in the active language. */
function previewErrorOf(artifactId: string): string | undefined {
  const failure = previewErrors[artifactId];
  return failure ? appErrorMessage(failure) : undefined;
}

function previewErrorDetailsOf(artifactId: string): string | null {
  return appErrorDetails(previewErrors[artifactId]);
}

function candidateCountOf(view: TaskView): number {
  return imageCandidatesOf(view).length;
}

/** How many images the plane actually received, per the runtime's own record. */
function placedImageCountOf(view: TaskView): number {
  return planeOf(view).image_count ?? candidateCountOf(view);
}

/** The confirmation timestamp is an event the user caused, so it is localised. */
function confirmedAtTextOf(view: TaskView): string {
  return formatEventTime(confirmedAtOf(view) ?? "");
}

/** Recovery note written by the runtime when a task survived an interruption. */
function recoveryOf(view: TaskView): { action: string; detail: string } | null {
  const value = view.task.result?.recovery;
  if (!value || typeof value !== "object") return null;
  const note = value as { action?: unknown; detail?: unknown };
  if (typeof note.action !== "string") return null;
  return { action: note.action, detail: typeof note.detail === "string" ? note.detail : "" };
}

function isOpening(taskId: string): boolean {
  return openingTaskId.value === taskId;
}

function confirmedAtOf(view: TaskView): string | null {
  const confirmation = view.task.result?.confirmation;
  if (!confirmation || typeof confirmation !== "object") return null;
  const value = (confirmation as { confirmed_at?: unknown }).confirmed_at;
  return typeof value === "string" ? value : null;
}

function confirmedIdsOf(view: TaskView): string[] {
  const confirmation = view.task.result?.confirmation;
  if (!confirmation || typeof confirmation !== "object") return [];
  const value = (confirmation as { artifact_ids?: unknown }).artifact_ids;
  return Array.isArray(value) ? value.filter((id): id is string => typeof id === "string") : [];
}

/** Candidates stay on screen after confirmation so the user can see what was used. */
function showsCandidates(view: TaskView): boolean {
  return view.task.status === "waiting_for_confirmation" || confirmedIdsOf(view).length > 0;
}

/**
 * Only image artifacts are selectable. A confirmed task also owns the ``.blend``
 * it produced, and that one must never show up as a candidate card.
 */
function imageCandidatesOf(view: TaskView): ArtifactView[] {
  return view.artifacts.filter((artifact) => artifact.kind === "image");
}

function isChosen(view: TaskView, artifactId: string): boolean {
  return isSelected(view.task.task_id, artifactId) || confirmedIdsOf(view).includes(artifactId);
}

function canEditSelection(view: TaskView): boolean {
  return view.task.status === "waiting_for_confirmation" && !busy(view);
}

function busy(view: TaskView): boolean {
  return busyTaskId.value === view.task.task_id;
}

function selectionCount(view: TaskView): number {
  return selected(view.task.task_id).length;
}

function clearSelection(taskId: string): void {
  for (const artifactId of selected(taskId)) {
    toggle(taskId, artifactId);
  }
}
</script>

<template>
  <section class="page references-page">
    <PageHeader :title="t('references.title')" :description="t('references.intro')" />

    <form class="search" @submit.prevent="submit">
      <label class="search__field">
        <span class="search__label">{{ t("references.searchQuery") }}</span>
        <input
          ref="queryInput"
          v-model="query"
          type="search"
          name="query"
          :placeholder="t('references.searchPlaceholder')"
          maxlength="200"
          :disabled="submitting"
        />
      </label>
      <label class="search__field search__field--small">
        <span class="search__label">{{ t("references.candidatesLabel") }}</span>
        <input
          v-model.number="limit"
          type="number"
          name="limit"
          inputmode="numeric"
          :min="MIN_LIMIT"
          :max="MAX_LIMIT"
          step="1"
          :aria-invalid="limitError ? 'true' : undefined"
          :aria-describedby="limitError ? 'candidate-limit-error' : undefined"
          :disabled="submitting"
        />
      </label>
      <AppButton
        type="submit"
        variant="primary"
        data-test="submit"
        :disabled="!canSubmit"
        :loading="submitting"
      >
        {{ submitting ? t("references.working") : t("references.collect") }}
      </AppButton>
      <p v-if="limitError" id="candidate-limit-error" class="search__error" role="alert">
        <AppIcon name="alert-triangle" :size="16" />
        <span>{{ limitError }}</span>
      </p>
    </form>

    <NoticeBanner
      v-if="error"
      tone="error"
      class="banner"
      :class="{ 'banner--offline': offline }"
      role="alert"
    >
      <span>{{ appErrorMessage(error) }}</span>
      <TechnicalDetails :detail="appErrorDetails(error)" />
      <template #actions>
        <AppButton variant="link" size="sm" @click="refresh()">{{ t("common.retry") }}</AppButton>
      </template>
    </NoticeBanner>

    <LoadingState
      v-if="state === 'loading' && views.length === 0"
      :message="t('references.loadingTasks')"
    />

    <ErrorState
      v-else-if="state === 'error' && views.length === 0"
      :title="offline ? t('app.runtimeUnavailable') : t('references.loadFailed')"
      :message="appErrorMessage(error)"
      :detail="appErrorDetails(error)"
      @retry="refresh()"
    />

    <EmptyState
      v-else-if="views.length === 0"
      :title="t('references.emptyTitle')"
      :description="t('references.emptyDescription')"
      icon="references"
      :heading-level="2"
    >
      <AppButton variant="secondary" @click="focusSearch">{{
        t("references.emptyAction")
      }}</AppButton>
    </EmptyState>

    <template v-else>
      <article v-for="view in views" :key="view.task.task_id" class="task">
        <header class="task__head">
          <div class="task__heading">
            <h2>{{ queryOf(view) }}</h2>
            <p class="task__meta">
              <span class="dw-mono">{{ view.task.task_id }}</span>
              <span aria-hidden="true">·</span>
              <span>{{
                t(
                  "references.candidateCount",
                  { count: n(candidateCountOf(view), "integer") },
                  candidateCountOf(view),
                )
              }}</span>
              <span aria-hidden="true">·</span>
              <time :datetime="view.task.updated_at" :title="view.task.updated_at">{{
                t("references.updatedAt", { timestamp: formatEventTime(view.task.updated_at) })
              }}</time>
            </p>
          </div>
          <StatusBadge :status="view.task.status" />
        </header>

        <p v-if="view.task.status === 'running' || view.task.status === 'pending'" class="note">
          {{ t("references.collecting") }}
        </p>

        <NoticeBanner
          v-if="view.task.error"
          tone="error"
          class="error"
          role="alert"
          :data-error-code="view.task.error.code"
        >
          <span>{{ taskErrorText(view.task.error.code) }}</span>
          <TechnicalDetails :detail="`${view.task.error.code}: ${view.task.error.message}`" />
        </NoticeBanner>

        <NoticeBanner
          v-if="recoveryOf(view)"
          tone="info"
          class="note note--recovery"
          data-test="recovery-note"
          :data-recovery-action="recoveryOf(view)!.action"
        >
          <span>{{
            t("references.recoveryNote", {
              action: recoveryActionLabel(recoveryOf(view)!.action),
            })
          }}</span>
          <TechnicalDetails :detail="recoveryOf(view)!.detail" />
        </NoticeBanner>

        <ul v-if="failuresOf(view).length" class="failures">
          <li class="failures__head">
            {{
              t(
                "references.failuresHead",
                { count: n(failuresOf(view).length, "integer") },
                failuresOf(view).length,
              )
            }}
          </li>
          <li v-for="failure in failuresOf(view)" :key="failure.url" class="failures__item">
            <span class="dw-mono failures__url">{{ failure.url }}</span>
            <TechnicalDetails :detail="failure.reason" />
          </li>
        </ul>

        <template v-if="showsCandidates(view)">
          <p v-if="view.task.status === 'waiting_for_confirmation'" class="note">
            {{ t("references.selectHint") }}
          </p>
          <div class="grid">
            <ReferenceCard
              v-for="artifact in imageCandidatesOf(view)"
              :key="artifact.artifact_id"
              :artifact="artifact"
              :selected="isChosen(view, artifact.artifact_id)"
              :preview="previews[artifact.artifact_id]"
              :preview-error="previewErrorOf(artifact.artifact_id)"
              :preview-error-detail="previewErrorDetailsOf(artifact.artifact_id)"
              :loading="loadingPreviews[artifact.artifact_id]"
              :disabled="!canEditSelection(view)"
              @toggle="toggle(view.task.task_id, artifact.artifact_id)"
            />
          </div>
        </template>

        <div v-if="view.task.status === 'waiting_for_confirmation'" class="actions">
          <label class="search__field search__field--plane">
            <span class="search__label">{{ t("references.planeName") }}</span>
            <input
              v-model="planeNames[view.task.task_id]"
              data-test="plane-name"
              type="text"
              maxlength="64"
              :placeholder="t('references.planeNamePlaceholder')"
              :disabled="busy(view)"
            />
          </label>
          <p class="actions__count">
            {{
              t(
                "references.selectedCount",
                { count: n(selectionCount(view), "integer") },
                selectionCount(view),
              )
            }}
          </p>
          <div class="actions__buttons">
            <AppButton
              variant="link"
              size="sm"
              :disabled="selectionCount(view) === 0 || busy(view)"
              @click="clearSelection(view.task.task_id)"
            >
              {{ t("common.clear") }}
            </AppButton>
            <AppButton
              variant="danger"
              size="sm"
              data-test="cancel"
              :disabled="busy(view)"
              @click="cancel(view.task.task_id)"
            >
              {{ t("references.cancelTask") }}
            </AppButton>
            <AppButton
              variant="primary"
              size="sm"
              data-test="confirm"
              :disabled="selectionCount(view) === 0 || busy(view)"
              :loading="busy(view)"
              @click="confirm(view.task.task_id, planeNames[view.task.task_id])"
            >
              {{ busy(view) ? t("references.confirming") : t("references.confirm") }}
            </AppButton>
          </div>
        </div>

        <template v-if="view.task.status === 'succeeded'">
          <NoticeBanner tone="success" class="success" :title="confirmedAtOf(view) ?? undefined">
            {{
              t(
                "references.confirmed",
                {
                  timestamp: confirmedAtTextOf(view),
                  plane: planeOf(view).name ?? t("references.planeFallback"),
                  count: n(placedImageCountOf(view), "integer"),
                },
                placedImageCountOf(view),
              )
            }}
          </NoticeBanner>

          <div v-if="blendFileOf(view)" class="produced" data-test="produced">
            <div class="produced__meta">
              <strong>{{ t("references.blendScene") }}</strong>
              <span v-if="blendArtifactOf(view)" class="dw-mono">
                {{ t("references.blendArtifact", { id: blendArtifactOf(view) }) }}</span
              >
              <span class="produced__size">{{ formatBytes(blendFileOf(view)!.size_bytes) }}</span>
              <time
                :datetime="blendFileOf(view)!.created_at"
                :title="blendFileOf(view)!.created_at"
                >{{
                  t("references.createdAt", {
                    timestamp: formatEventTime(blendFileOf(view)!.created_at),
                  })
                }}</time
              >
              <span class="dw-mono">{{
                blendFileOf(view)!.media_type ?? "application/x-blender"
              }}</span>
              <span v-if="objectNamesOf(view).length">
                {{
                  t(
                    "references.objectCount",
                    { count: n(objectNamesOf(view).length, "integer") },
                    objectNamesOf(view).length,
                  )
                }}
                <span class="dw-mono">{{ formatList(objectNamesOf(view)) }}</span>
              </span>
            </div>
            <p class="note">{{ t("references.blendNote") }}</p>
            <div class="produced__actions">
              <AppButton
                variant="secondary"
                size="sm"
                data-test="reveal-artifact"
                :disabled="isOpening(view.task.task_id)"
                @click="openProduced(view.task.task_id, blendFileOf(view)!.artifact_id, 'reveal')"
              >
                <AppIcon name="folder" :size="16" />
                {{ t("references.showInFolder") }}
              </AppButton>
              <AppButton
                variant="secondary"
                size="sm"
                data-test="open-artifact"
                :disabled="isOpening(view.task.task_id)"
                @click="openProduced(view.task.task_id, blendFileOf(view)!.artifact_id, 'open')"
              >
                <AppIcon name="external-link" :size="16" />
                {{ t("references.openInBlender") }}
              </AppButton>
            </div>
            <NoticeBanner
              v-if="openErrors[view.task.task_id]"
              tone="error"
              class="error"
              role="alert"
              data-test="open-error"
            >
              <span>{{ appErrorMessage(openErrors[view.task.task_id]) }}</span>
              <TechnicalDetails :detail="appErrorDetails(openErrors[view.task.task_id])" />
            </NoticeBanner>
          </div>

          <NoticeBanner
            v-else-if="blendArtifactOf(view)"
            tone="error"
            class="error"
            role="alert"
            data-test="missing-artifact"
          >
            <span>{{ t("references.missingArtifact", { id: blendArtifactOf(view) }) }}</span>
          </NoticeBanner>

          <NoticeBanner
            v-if="blendWarningOf(view)"
            tone="warning"
            class="error"
            role="alert"
            data-test="blend-warning"
          >
            <span>{{ t("references.blendWarning") }}</span>
            <TechnicalDetails :detail="blendWarningOf(view)" />
          </NoticeBanner>
        </template>
      </article>
    </template>
  </section>
</template>

<style scoped>
.references-page {
  display: grid;
  gap: var(--dw-space-5);
}
.search {
  display: flex;
  align-items: flex-end;
  gap: var(--dw-space-3);
  flex-wrap: wrap;
  padding: var(--dw-space-4) var(--dw-space-5);
  border: 1px solid var(--dw-border);
  border-radius: var(--dw-radius-lg);
  background: var(--dw-surface);
  box-shadow: var(--dw-shadow-sm);
}
.search__field {
  display: flex;
  flex-direction: column;
  gap: var(--dw-space-2);
  flex: 1 1 18rem;
  min-width: 0;
}
.search__field--small {
  flex: 0 0 9rem;
}
.search__field--plane {
  flex: 0 1 14rem;
}
.search__label {
  font-size: var(--dw-text-xs);
  letter-spacing: 0.04em;
  color: var(--dw-muted);
}
input {
  width: 100%;
  min-height: 36px;
  padding: 0 10px;
  border: 1px solid var(--dw-control-border);
  border-radius: var(--dw-radius-md);
  background: var(--dw-bg);
  color: var(--dw-text);
  font: inherit;
  font-size: var(--dw-text-sm);
  transition:
    border-color var(--dw-duration-fast) var(--dw-ease),
    box-shadow var(--dw-duration-fast) var(--dw-ease);
}
input::placeholder {
  color: var(--dw-muted);
  opacity: 1;
}
input:hover:not(:disabled) {
  border-color: var(--dw-control-border-hover);
}
input:focus-visible {
  outline: none;
  border-color: var(--dw-accent);
  box-shadow: var(--dw-focus-ring);
}
input[aria-invalid="true"] {
  border-color: var(--dw-danger);
}
input[aria-invalid="true"]:focus-visible {
  box-shadow:
    0 0 0 3px var(--dw-danger-soft),
    var(--dw-focus-ring);
}
input:disabled {
  background: var(--dw-disabled-bg);
  border-color: var(--dw-border);
  color: var(--dw-disabled-text);
  cursor: not-allowed;
}
.search__error {
  display: flex;
  align-items: center;
  gap: var(--dw-space-2);
  flex-basis: 100%;
  margin: 0;
  color: var(--dw-danger);
  font-size: var(--dw-text-sm);
}
.banner {
  align-items: center;
}
.task {
  display: grid;
  gap: var(--dw-space-4);
  padding: var(--dw-space-5) var(--dw-space-6);
  border: 1px solid var(--dw-border);
  border-radius: var(--dw-radius-lg);
  background: var(--dw-surface);
  box-shadow: var(--dw-shadow-sm);
}
.task__head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--dw-space-4);
}
.task__heading {
  min-width: 0;
}
.task__head h2 {
  margin: 0 0 var(--dw-space-1);
  font-size: var(--dw-text-md);
  font-weight: 600;
  line-height: var(--dw-leading-tight);
  letter-spacing: -0.01em;
  overflow-wrap: anywhere;
}
.task__meta {
  margin: 0;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--dw-space-2);
  color: var(--dw-muted);
  font-size: var(--dw-text-xs);
  font-variant-numeric: tabular-nums;
}
.task__meta .dw-mono {
  overflow-wrap: anywhere;
}
.grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: var(--dw-space-3);
}
.actions {
  display: flex;
  align-items: flex-end;
  gap: var(--dw-space-3);
  flex-wrap: wrap;
  padding-top: var(--dw-space-4);
  border-top: 1px solid var(--dw-border);
}
.actions__count {
  margin: 0;
  flex: 1;
  min-width: max-content;
  padding-bottom: 9px;
  font-size: var(--dw-text-sm);
  color: var(--dw-muted);
  font-variant-numeric: tabular-nums;
}
.actions__buttons {
  display: flex;
  align-items: center;
  gap: var(--dw-space-2);
  flex-wrap: wrap;
}
.note {
  margin: 0;
  color: var(--dw-muted);
  font-size: var(--dw-text-sm);
}
.note--recovery {
  color: var(--dw-info);
}
.error {
  margin: 0;
}
.failures {
  margin: 0;
  padding: var(--dw-space-3) var(--dw-space-4);
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: var(--dw-space-2);
  border: 1px solid color-mix(in srgb, var(--dw-warn) 30%, transparent);
  border-radius: var(--dw-radius-md);
  background: var(--dw-warn-soft);
  color: var(--dw-warn);
  font-size: var(--dw-text-xs);
}
.failures__head {
  font-size: var(--dw-text-sm);
  font-weight: 600;
}
.failures__item {
  display: flex;
  flex-direction: column;
  gap: var(--dw-space-1);
  padding-left: var(--dw-space-3);
  border-left: 2px solid color-mix(in srgb, var(--dw-warn) 45%, transparent);
  min-width: 0;
  color: var(--dw-text-secondary);
}
.failures__url {
  overflow-wrap: anywhere;
  color: var(--dw-text);
}
.success {
  margin: 0;
}
.produced {
  display: grid;
  gap: var(--dw-space-3);
  padding: var(--dw-space-4);
  border: 1px solid color-mix(in srgb, var(--dw-ok) 30%, transparent);
  border-radius: var(--dw-radius-md);
  background: var(--dw-ok-soft);
}
.produced__meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--dw-space-2) var(--dw-space-4);
  font-size: var(--dw-text-xs);
  color: var(--dw-text-secondary);
  font-variant-numeric: tabular-nums;
}
.produced__meta strong {
  font-size: var(--dw-text-sm);
  color: var(--dw-text);
}
.produced__size {
  color: var(--dw-text);
}
.produced__actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--dw-space-2);
}
@media (max-width: 920px) {
  .task {
    padding: var(--dw-space-4);
  }
  .task__head {
    flex-wrap: wrap;
  }
  .search__field--small,
  .search__field--plane {
    flex: 1 1 9rem;
  }
  .actions__count {
    padding-bottom: 0;
  }
}
</style>
