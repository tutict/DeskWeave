<script setup lang="ts">
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";

import AppIcon from "./AppIcon.vue";
import type { IconName } from "./icons";
import { THEME_PREFERENCES, useTheme, type ThemePreference } from "../lib/theme";

const { t } = useI18n();
const { preference, resolved, setPreference } = useTheme();

const group = ref<HTMLElement | null>(null);

const labels: Record<ThemePreference, string> = {
  system: "themeSystem",
  light: "themeLight",
  dark: "themeDark",
};

const icons: Record<ThemePreference, IconName> = {
  system: "monitor",
  light: "sun",
  dark: "moon",
};

const options = computed(() =>
  THEME_PREFERENCES.map((value) => ({
    value,
    label: t(`settings.${labels[value]}`),
    icon: icons[value],
  })),
);

const currentThemeLabel = computed(() =>
  resolved.value === "light" ? t("settings.themeLight") : t("settings.themeDark"),
);

function select(next: ThemePreference): void {
  setPreference(next);
}

function radioButtons(): HTMLButtonElement[] {
  return Array.from(group.value?.querySelectorAll<HTMLButtonElement>("[role='radio']") ?? []);
}

function focusChoice(index: number): void {
  radioButtons()[index]?.focus();
}

function onKeydown(event: KeyboardEvent): void {
  const buttons = radioButtons();
  if (buttons.length === 0) return;
  const active = document.activeElement;
  const focusedIndex = buttons.findIndex((button) => button === active);
  const currentIndex = THEME_PREFERENCES.indexOf(preference.value);
  const startIndex = focusedIndex >= 0 ? focusedIndex : Math.max(currentIndex, 0);
  let nextIndex: number | null = null;
  switch (event.key) {
    case "ArrowRight":
    case "ArrowDown":
      nextIndex = (startIndex + 1) % THEME_PREFERENCES.length;
      break;
    case "ArrowLeft":
    case "ArrowUp":
      nextIndex = (startIndex - 1 + THEME_PREFERENCES.length) % THEME_PREFERENCES.length;
      break;
    case "Home":
      nextIndex = 0;
      break;
    case "End":
      nextIndex = THEME_PREFERENCES.length - 1;
      break;
    default:
      return;
  }
  event.preventDefault();
  const next = THEME_PREFERENCES[nextIndex]!;
  select(next);
  focusChoice(nextIndex!);
}
</script>

<template>
  <div class="theme-switcher">
    <div
      ref="group"
      class="theme-switcher__options"
      role="radiogroup"
      :aria-label="t('settings.themeGroupLabel')"
      data-test="theme-options"
      @keydown="onKeydown"
    >
      <button
        v-for="option in options"
        :key="option.value"
        type="button"
        class="theme-option"
        :class="{ 'theme-option--selected': preference === option.value }"
        role="radio"
        :aria-checked="preference === option.value"
        :data-theme-choice="option.value"
        :tabindex="preference === option.value ? 0 : -1"
        @click="select(option.value)"
      >
        <AppIcon :name="option.icon" :size="16" />
        <span>{{ option.label }}</span>
      </button>
    </div>
    <p v-if="preference === 'system'" class="theme-switcher__hint" aria-live="polite">
      {{ t("settings.themeSystemHint", { theme: currentThemeLabel }) }}
    </p>
  </div>
</template>

<style scoped>
.theme-switcher {
  display: flex;
  flex-direction: column;
  gap: var(--dw-space-2);
  align-items: flex-start;
}
.theme-switcher__options {
  display: inline-flex;
  gap: 2px;
  padding: 2px;
  border: 1px solid var(--dw-control-border);
  border-radius: var(--dw-radius-md);
  background: var(--dw-surface-raised);
}
.theme-option {
  display: inline-flex;
  align-items: center;
  gap: var(--dw-space-2);
  min-height: 32px;
  padding: 0 var(--dw-space-3);
  border: 1px solid transparent;
  border-radius: var(--dw-radius-sm);
  background: transparent;
  color: var(--dw-muted);
  font: inherit;
  font-size: var(--dw-text-sm);
  font-weight: 500;
  cursor: pointer;
  transition:
    background-color var(--dw-duration-fast) var(--dw-ease),
    color var(--dw-duration-fast) var(--dw-ease),
    border-color var(--dw-duration-fast) var(--dw-ease);
}
.theme-option:hover:not(.theme-option--selected) {
  background: var(--dw-surface-hover);
  color: var(--dw-text);
}
.theme-option:focus-visible {
  outline: none;
  box-shadow: var(--dw-focus-ring);
}
.theme-option--selected {
  background: var(--dw-accent-soft);
  border-color: color-mix(in srgb, var(--dw-accent) 35%, transparent);
  color: var(--dw-accent-text);
  font-weight: 600;
}
.theme-switcher__hint {
  margin: 0;
  color: var(--dw-muted);
  font-size: var(--dw-text-xs);
}
</style>
