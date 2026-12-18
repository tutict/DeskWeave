<script setup lang="ts">
import { useI18n } from "vue-i18n";

import AppButton from "../components/AppButton.vue";
import AppSpinner from "../components/AppSpinner.vue";
import CopyButton from "../components/CopyButton.vue";
import EmptyState from "../components/EmptyState.vue";
import PageHeader from "../components/PageHeader.vue";
import StatusBadge from "../components/StatusBadge.vue";
import { formatEventTime } from "../i18n";
import { taskName } from "../i18n/presentation";
import type { TaskRecord } from "../lib/runtimeClient";

withDefaults(defineProps<{ tasks: TaskRecord[]; refreshing?: boolean }>(), { refreshing: false });

defineEmits<{ navigate: ["references"] }>();

const { t, n } = useI18n();
</script>

<template>
  <section class="page tasks-page">
    <PageHeader :title="t('tasks.title')" :description="t('tasks.description')">
      <template #actions>
        <span v-if="tasks.length > 0" class="tasks__count">{{
          t("tasks.total", { count: n(tasks.length, "integer") }, tasks.length)
        }}</span>
        <span v-if="refreshing" class="tasks__refreshing" role="status">
          <AppSpinner size="sm" />
          {{ t("common.refreshing") }}
        </span>
      </template>
    </PageHeader>

    <EmptyState
      v-if="tasks.length === 0"
      :title="t('tasks.emptyTitle')"
      :description="t('tasks.emptyDescription')"
      icon="tasks"
      :heading-level="2"
    >
      <AppButton variant="primary" @click="$emit('navigate', 'references')">{{
        t("tasks.emptyAction")
      }}</AppButton>
    </EmptyState>

    <div v-else class="table-wrap">
      <table class="tasks">
        <thead>
          <tr>
            <th>{{ t("tasks.columnTask") }}</th>
            <th>{{ t("tasks.columnStatus") }}</th>
            <th class="tasks__col-run">{{ t("tasks.columnRun") }}</th>
            <th class="tasks__col-updated">{{ t("tasks.columnUpdated") }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="task in tasks" :key="task.task_id">
            <td>
              <div class="task-cell">
                <span class="task-cell__name">{{ taskName(task) }}</span>
                <span class="task-cell__id dw-mono">{{ task.task_id }}</span>
              </div>
            </td>
            <td class="tasks__status"><StatusBadge :status="task.status" /></td>
            <td class="tasks__col-run">
              <div class="run-cell">
                <span class="run-cell__id dw-mono" :title="task.run_id">{{ task.run_id }}</span>
                <CopyButton :value="task.run_id" />
              </div>
            </td>
            <td class="tasks__col-updated">
              <time
                class="tasks__time dw-mono"
                :datetime="task.updated_at"
                :title="task.updated_at"
                >{{ formatEventTime(task.updated_at) }}</time
              >
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>

<style scoped>
.tasks-page {
  display: grid;
  gap: var(--dw-space-5);
}
.tasks__count {
  color: var(--dw-muted);
  font-size: var(--dw-text-sm);
  font-variant-numeric: tabular-nums;
}
.tasks__refreshing {
  display: inline-flex;
  align-items: center;
  gap: var(--dw-space-2);
  color: var(--dw-muted);
  font-size: var(--dw-text-xs);
}
.table-wrap {
  border: 1px solid var(--dw-border);
  border-radius: var(--dw-radius-lg);
  background: var(--dw-surface);
  box-shadow: var(--dw-shadow-sm);
  overflow-x: auto;
}
.tasks {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--dw-text-base);
}
.tasks th {
  padding: var(--dw-space-3) var(--dw-space-4);
  border-bottom: 1px solid var(--dw-border);
  background: var(--dw-surface-raised);
  color: var(--dw-muted);
  font-size: var(--dw-text-xs);
  font-weight: 600;
  letter-spacing: 0.04em;
  text-align: left;
  white-space: nowrap;
}
.tasks td {
  padding: var(--dw-space-3) var(--dw-space-4);
  border-bottom: 1px solid var(--dw-border);
  vertical-align: middle;
}
.tasks tbody tr:last-child td {
  border-bottom: none;
}
.tasks tbody tr {
  transition: background-color var(--dw-duration-fast) var(--dw-ease);
}
.tasks tbody tr:hover {
  background: var(--dw-surface-hover);
}
.task-cell {
  display: grid;
  gap: 1px;
  min-width: 0;
}
.task-cell__name {
  font-size: var(--dw-text-base);
  font-weight: 600;
  line-height: var(--dw-leading-tight);
  color: var(--dw-text);
}
.task-cell__id {
  color: var(--dw-muted);
  font-size: var(--dw-text-xs);
  overflow-wrap: anywhere;
}
.tasks__status {
  width: 1%;
  white-space: nowrap;
}
.run-cell {
  display: flex;
  align-items: center;
  gap: var(--dw-space-1);
  min-width: 0;
}
.run-cell__id {
  flex: 1;
  min-width: 0;
  max-width: 18ch;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--dw-muted);
  font-size: var(--dw-text-xs);
}
.run-cell .copy-btn {
  opacity: 0;
  transition: opacity var(--dw-duration-fast) var(--dw-ease);
}
.tasks tbody tr:hover .run-cell .copy-btn,
.tasks tbody tr:focus-within .run-cell .copy-btn {
  opacity: 1;
}
.tasks__col-updated {
  width: 1%;
  text-align: right;
  white-space: nowrap;
}
.tasks__time {
  color: var(--dw-muted);
  font-size: var(--dw-text-xs);
}
@media (hover: none) {
  .run-cell .copy-btn {
    opacity: 1;
  }
}
@media (max-width: 920px) {
  .tasks__col-run {
    display: none;
  }
  .tasks th,
  .tasks td {
    padding: var(--dw-space-3);
  }
}
</style>
