<script setup lang="ts">
withDefaults(defineProps<{ size?: "sm" | "md" }>(), { size: "sm" });
</script>

<template>
  <span class="spinner" :class="`spinner--${size}`" aria-hidden="true"></span>
</template>

<style scoped>
.spinner {
  display: inline-block;
  flex: none;
  border-radius: 50%;
  border: 2px solid color-mix(in srgb, currentColor 25%, transparent);
  border-top-color: currentColor;
  animation: spin 0.8s linear infinite;
}
.spinner--sm {
  width: 1rem;
  height: 1rem;
}
.spinner--md {
  width: 1.25rem;
  height: 1.25rem;
}
@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}
</style>
