<script setup lang="ts">
withDefaults(defineProps<{ title: string; description?: string }>(), { description: "" });
</script>

<template>
  <header class="page-header">
    <div class="page-header__copy">
      <h1 class="page-header__title">{{ title }}</h1>
      <p v-if="description" class="page-header__description">{{ description }}</p>
    </div>
    <div v-if="$slots.actions" class="page-header__actions"><slot name="actions" /></div>
  </header>
</template>

<style scoped>
.page-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--dw-space-4);
  flex-wrap: wrap;
}
.page-header__copy {
  min-width: 0;
}
.page-header__title {
  margin: 0;
  font-size: var(--dw-text-lg);
  font-weight: 600;
  line-height: var(--dw-leading-tight);
  letter-spacing: -0.01em;
  color: var(--dw-text);
}
.page-header__description {
  margin: var(--dw-space-2) 0 0;
  max-width: 70ch;
  color: var(--dw-muted);
  font-size: var(--dw-text-sm);
}
.page-header__actions {
  display: flex;
  align-items: center;
  gap: var(--dw-space-2);
  flex: none;
  padding-top: 2px;
}
</style>
