<script setup lang="ts">
import AppIcon from "./AppIcon.vue";
import type { IconName } from "./icons";

withDefaults(
  defineProps<{
    title: string;
    description?: string;
    icon?: IconName;
    headingLevel?: 2 | 3;
  }>(),
  { description: "", icon: undefined, headingLevel: 3 },
);
</script>

<template>
  <div class="state state--empty">
    <span v-if="icon" class="state__icon"><AppIcon :name="icon" :size="20" /></span>
    <component :is="`h${headingLevel}`" class="state__title">{{ title }}</component>
    <p v-if="description" class="state__description">{{ description }}</p>
    <div v-if="$slots.default" class="state__actions"><slot /></div>
  </div>
</template>

<style scoped>
.state {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: var(--dw-space-2);
  padding: var(--dw-space-8) var(--dw-space-6);
  border: 1px dashed var(--dw-border-strong);
  border-radius: var(--dw-radius-lg);
  background: var(--dw-surface);
  text-align: center;
  color: var(--dw-muted);
}
.state__icon {
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  margin-bottom: var(--dw-space-1);
  border: 1px solid var(--dw-border);
  border-radius: var(--dw-radius-md);
  background: var(--dw-surface-raised);
  color: var(--dw-muted);
}
.state__title {
  margin: 0;
  color: var(--dw-text);
  font-size: var(--dw-text-md);
  font-weight: 600;
  line-height: var(--dw-leading-tight);
}
.state__description {
  margin: 0;
  max-width: 52ch;
  font-size: var(--dw-text-sm);
}
.state__actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: var(--dw-space-2);
  margin-top: var(--dw-space-2);
}
</style>
