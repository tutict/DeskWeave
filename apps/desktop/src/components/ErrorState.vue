<script setup lang="ts">
import { useI18n } from "vue-i18n";

import AppButton from "./AppButton.vue";
import NoticeBanner from "./NoticeBanner.vue";
import TechnicalDetails from "./TechnicalDetails.vue";

defineProps<{ title?: string; message: string; detail?: string | null }>();
defineEmits<{ retry: [] }>();

const { t } = useI18n();
</script>

<template>
  <div class="state state--error" role="alert">
    <NoticeBanner tone="error">
      <h3 class="state__title">{{ title ?? t("common.somethingWentWrong") }}</h3>
      <p class="state__message">{{ message }}</p>
      <TechnicalDetails :detail="detail" />
      <template #actions>
        <AppButton variant="danger" size="sm" @click="$emit('retry')">{{
          t("common.retry")
        }}</AppButton>
      </template>
    </NoticeBanner>
  </div>
</template>

<style scoped>
.state {
  max-width: 720px;
}
.state__title {
  margin: 0 0 var(--dw-space-1);
  font-size: var(--dw-text-md);
  font-weight: 600;
  line-height: var(--dw-leading-tight);
  color: inherit;
}
.state__message {
  margin: 0;
  font-size: var(--dw-text-sm);
  color: inherit;
}
</style>
