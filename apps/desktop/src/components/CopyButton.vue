<script setup lang="ts">
import { onBeforeUnmount, ref } from "vue";
import { useI18n } from "vue-i18n";

import AppIcon from "./AppIcon.vue";

const props = defineProps<{ value: string }>();
const { t } = useI18n();

const copied = ref(false);
let resetTimer: ReturnType<typeof setTimeout> | null = null;

async function writeClipboard(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    // Fall through to the legacy path when the webview denies clipboard access.
  }
  try {
    const area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.opacity = "0";
    document.body.appendChild(area);
    area.select();
    const ok = document.execCommand("copy");
    document.body.removeChild(area);
    return ok;
  } catch {
    return false;
  }
}

async function copy(): Promise<void> {
  if (!props.value) return;
  const ok = await writeClipboard(props.value);
  if (!ok) return;
  copied.value = true;
  if (resetTimer !== null) clearTimeout(resetTimer);
  resetTimer = setTimeout(() => {
    copied.value = false;
    resetTimer = null;
  }, 1500);
}

onBeforeUnmount(() => {
  if (resetTimer !== null) clearTimeout(resetTimer);
});
</script>

<template>
  <button
    type="button"
    class="copy-btn"
    :class="{ 'copy-btn--copied': copied }"
    :aria-label="copied ? t('common.copied') : t('common.copy')"
    :title="copied ? t('common.copied') : t('common.copy')"
    @click.stop="copy"
  >
    <AppIcon :name="copied ? 'check' : 'copy'" :size="16" />
  </button>
</template>

<style scoped>
.copy-btn {
  display: inline-grid;
  place-items: center;
  flex: none;
  width: 32px;
  height: 32px;
  padding: 0;
  border: 1px solid transparent;
  border-radius: var(--dw-radius-sm);
  background: transparent;
  color: var(--dw-muted);
  cursor: pointer;
  transition:
    background-color var(--dw-duration-fast) var(--dw-ease),
    color var(--dw-duration-fast) var(--dw-ease);
}
.copy-btn:hover {
  background: var(--dw-surface-hover);
  color: var(--dw-text);
}
.copy-btn:focus-visible {
  outline: none;
  box-shadow: var(--dw-focus-ring);
}
.copy-btn--copied {
  color: var(--dw-ok);
}
</style>
