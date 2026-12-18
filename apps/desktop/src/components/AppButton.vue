<script setup lang="ts">
import AppSpinner from "./AppSpinner.vue";

withDefaults(
  defineProps<{
    variant?: "primary" | "secondary" | "ghost" | "danger" | "link";
    size?: "sm" | "md";
    type?: "button" | "submit";
    disabled?: boolean;
    loading?: boolean;
  }>(),
  { variant: "secondary", size: "md", type: "button", disabled: false, loading: false },
);
</script>

<template>
  <button
    class="dw-btn"
    :class="[`dw-btn--${variant}`, `dw-btn--${size}`, { 'dw-btn--loading': loading }]"
    :type="type"
    :disabled="disabled || loading"
    :aria-busy="loading ? 'true' : undefined"
  >
    <AppSpinner v-if="loading" size="sm" class="dw-btn__spinner" />
    <slot />
  </button>
</template>

<style scoped>
.dw-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: var(--dw-space-2);
  border: 1px solid transparent;
  border-radius: var(--dw-radius-md);
  font: inherit;
  font-size: var(--dw-text-sm);
  font-weight: 500;
  line-height: 1;
  white-space: nowrap;
  cursor: pointer;
  transition:
    background-color var(--dw-duration-fast) var(--dw-ease),
    border-color var(--dw-duration-fast) var(--dw-ease),
    color var(--dw-duration-fast) var(--dw-ease);
}
.dw-btn--sm {
  min-height: 28px;
  padding: 0 10px;
}
.dw-btn--md {
  min-height: 36px;
  padding: 0 14px;
  font-size: var(--dw-text-base);
}
.dw-btn--primary {
  background: var(--dw-accent);
  border-color: var(--dw-accent);
  color: var(--dw-on-accent);
  font-weight: 600;
}
.dw-btn--primary:hover:not(:disabled) {
  background: var(--dw-accent-hover);
  border-color: var(--dw-accent-hover);
}
.dw-btn--primary:active:not(:disabled) {
  background: var(--dw-accent-active);
  border-color: var(--dw-accent-active);
}
.dw-btn--secondary {
  background: var(--dw-surface-raised);
  border-color: var(--dw-control-border);
  color: var(--dw-text);
}
.dw-btn--secondary:hover:not(:disabled) {
  background: var(--dw-surface-hover);
  border-color: var(--dw-control-border-hover);
}
.dw-btn--ghost {
  background: transparent;
  border-color: transparent;
  color: var(--dw-text-secondary);
}
.dw-btn--ghost:hover:not(:disabled) {
  background: var(--dw-surface-hover);
  color: var(--dw-text);
}
.dw-btn--danger {
  background: transparent;
  border-color: var(--dw-danger);
  color: var(--dw-danger);
}
.dw-btn--danger:hover:not(:disabled) {
  background: var(--dw-danger-soft);
}
.dw-btn--danger:active:not(:disabled) {
  background: color-mix(in srgb, var(--dw-danger) 20%, transparent);
}
.dw-btn--link {
  min-height: 28px;
  padding: 0 var(--dw-space-1);
  background: transparent;
  border-color: transparent;
  color: var(--dw-accent-text);
}
.dw-btn--link:hover:not(:disabled) {
  text-decoration: underline;
}
.dw-btn:disabled:not(.dw-btn--loading) {
  background: var(--dw-disabled-bg);
  border-color: var(--dw-border);
  color: var(--dw-disabled-text);
  cursor: not-allowed;
}
.dw-btn--ghost:disabled:not(.dw-btn--loading),
.dw-btn--link:disabled:not(.dw-btn--loading) {
  background: transparent;
  border-color: transparent;
}
.dw-btn--loading {
  cursor: progress;
}
.dw-btn__spinner {
  color: currentColor;
}
</style>
