<script setup lang="ts">
import { computed } from "vue";
import { useI18n } from "vue-i18n";

import AppIcon from "./AppIcon.vue";
import AppSpinner from "./AppSpinner.vue";
import { formatBytes } from "../i18n";
import type { ArtifactView } from "../lib/runtimeClient";

const props = defineProps<{
  artifact: ArtifactView;
  selected: boolean;
  preview?: string;
  previewError?: string;
  previewErrorDetail?: string | null;
  loading?: boolean;
  disabled?: boolean;
}>();

defineEmits<{ toggle: [] }>();

const { t, n } = useI18n();

const title = computed(
  () => props.artifact.metadata.title?.trim() || t("references.untitledCandidate"),
);

const dimensions = computed(() => {
  const { width, height } = props.artifact.metadata;
  return width && height ? `${n(width, "integer")} × ${n(height, "integer")}` : null;
});

const sizeLabel = computed(() => formatBytes(props.artifact.size_bytes));

const sourceHost = computed(() => {
  const url = props.artifact.metadata.source_page ?? props.artifact.metadata.original_url;
  if (!url) return null;
  try {
    return new URL(url).host;
  } catch {
    return null;
  }
});

const sourceHref = computed(() => props.artifact.metadata.source_page ?? null);
</script>

<template>
  <button
    type="button"
    class="card"
    :class="{ 'card--selected': selected, 'card--disabled': disabled }"
    role="checkbox"
    :data-test="`card-${artifact.artifact_id}`"
    :aria-checked="selected"
    :aria-label="selected ? t('references.deselect', { title }) : t('references.select', { title })"
    :disabled="disabled"
    @click="$emit('toggle')"
  >
    <div class="card__frame">
      <img v-if="preview" :src="preview" :alt="title" loading="lazy" />
      <div v-else-if="previewError" class="card__fallback">
        <AppIcon name="alert-triangle" :size="20" class="card__fallback-icon" />
        <p :title="previewErrorDetail ?? undefined">{{ previewError }}</p>
      </div>
      <div v-else class="card__fallback card__fallback--loading">
        <AppSpinner size="md" />
        <p>{{ t("references.loadingPreview") }}</p>
      </div>
    </div>

    <div class="card__meta">
      <p class="card__title" :title="title">{{ title }}</p>
      <p class="card__facts">
        <span v-if="dimensions">{{ dimensions }}</span>
        <span v-if="sizeLabel">{{ sizeLabel }}</span>
        <span v-if="sourceHost">{{ sourceHost }}</span>
      </p>
      <a
        v-if="sourceHref"
        class="card__link"
        :href="sourceHref"
        target="_blank"
        rel="noreferrer noopener"
        @click.stop
        >{{ t("references.openSourcePage") }}</a
      >
    </div>

    <span class="card__check" aria-hidden="true">
      <AppIcon v-if="selected" name="check" :size="16" />
    </span>
  </button>
</template>

<style scoped>
.card {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: var(--dw-space-2);
  padding: var(--dw-space-2);
  text-align: left;
  border: 2px solid var(--dw-border);
  border-radius: var(--dw-radius-md);
  background: var(--dw-surface);
  color: inherit;
  font: inherit;
  cursor: pointer;
  transition:
    border-color var(--dw-duration-fast) var(--dw-ease),
    box-shadow var(--dw-duration-fast) var(--dw-ease),
    background-color var(--dw-duration-fast) var(--dw-ease);
}
.card:hover:not(.card--disabled) {
  border-color: var(--dw-control-border-hover);
  box-shadow: var(--dw-shadow-sm);
}
.card:focus-visible {
  outline: none;
  box-shadow: var(--dw-focus-ring);
}
.card--selected {
  border-color: var(--dw-accent);
  background: color-mix(in srgb, var(--dw-accent) 5%, var(--dw-surface));
  box-shadow: 0 0 0 3px var(--dw-accent-soft);
}
.card--disabled {
  cursor: default;
  border-color: var(--dw-border);
}
.card--disabled.card--selected {
  border-color: var(--dw-accent);
}
.card--disabled .card__frame {
  filter: saturate(0.65);
}
.card__frame {
  aspect-ratio: 4 / 3;
  overflow: hidden;
  border-radius: var(--dw-radius-sm);
  background: var(--dw-bg);
  border: 1px solid var(--dw-border);
}
.card__frame img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}
.card__fallback {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: var(--dw-space-2);
  height: 100%;
  padding: var(--dw-space-2);
  color: var(--dw-muted);
  font-size: var(--dw-text-xs);
  text-align: center;
}
.card__fallback-icon {
  color: var(--dw-warn);
}
.card__fallback p {
  margin: 0;
}
.card__meta {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 0 var(--dw-space-1) var(--dw-space-1);
  min-width: 0;
}
.card__title {
  margin: 0;
  font-size: var(--dw-text-sm);
  font-weight: 600;
  line-height: var(--dw-leading-tight);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.card__facts {
  margin: 0;
  display: flex;
  flex-wrap: wrap;
  gap: var(--dw-space-2);
  color: var(--dw-muted);
  font-size: var(--dw-text-xs);
  font-variant-numeric: tabular-nums;
}
.card__link {
  font-size: var(--dw-text-xs);
  color: var(--dw-accent-text);
  width: fit-content;
  border-radius: var(--dw-radius-sm);
}
.card__link:hover {
  text-decoration: underline;
}
.card__check {
  position: absolute;
  top: var(--dw-space-3);
  right: var(--dw-space-3);
  display: grid;
  place-items: center;
  width: 24px;
  height: 24px;
  border-radius: 50%;
  border: 2px solid var(--dw-control-border);
  background: var(--dw-surface);
  color: var(--dw-on-accent);
  transition:
    background-color var(--dw-duration-fast) var(--dw-ease),
    border-color var(--dw-duration-fast) var(--dw-ease),
    transform var(--dw-duration-fast) var(--dw-ease);
}
.card--selected .card__check {
  background: var(--dw-accent);
  border-color: var(--dw-accent);
  transform: scale(1.04);
}
</style>
