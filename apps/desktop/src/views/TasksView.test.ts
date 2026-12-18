import { mount } from "@vue/test-utils";
import { nextTick } from "vue";
import { describe, expect, it } from "vitest";

import { setLocale } from "../i18n";
import type { TaskRecord } from "../lib/runtimeClient";
import TasksView from "./TasksView.vue";

const task: TaskRecord = {
  task_id: "task_1",
  run_id: "run_1",
  name: "Collect reference images: turnarounds",
  status: "waiting_for_confirmation",
  created_at: "2026-10-20T10:00:00Z",
  updated_at: "2026-10-20T10:01:05Z",
  result: { query: "turnarounds", candidates: [] },
};

describe("localised task records", () => {
  it("formats generated names, timestamps and status labels while preserving record values", async () => {
    setLocale("zh-CN", { persist: false });
    const wrapper = mount(TasksView, { props: { tasks: [task] } });
    expect(wrapper.text()).toContain("参考图采集：turnarounds");
    expect(wrapper.text()).toContain("等待确认");
    const time = wrapper.get("time");
    expect(time.attributes("datetime")).toBe(task.updated_at);
    expect(time.text()).not.toBe(task.updated_at);
    expect(time.text()).toContain("2026年");
    setLocale("en-US", { persist: false });
    await nextTick();
    expect(wrapper.text()).toContain("Collect reference images: turnarounds");
    expect(wrapper.text()).toContain("Awaiting confirmation");
    expect(time.text()).toContain("Oct");
    expect(task.name).toBe("Collect reference images: turnarounds");
    expect(task.status).toBe("waiting_for_confirmation");
  });

  it("preserves user-authored names even when a task contains a reference query", () => {
    setLocale("zh-CN", { persist: false });
    const wrapper = mount(TasksView, {
      props: { tasks: [{ ...task, name: "Storyboard shot 3" }] },
    });
    expect(wrapper.text()).toContain("Storyboard shot 3");
    expect(wrapper.text()).not.toContain("参考图采集：turnarounds");
  });

  it("offers a path to collecting references from the empty state", async () => {
    setLocale("en-US", { persist: false });
    const wrapper = mount(TasksView, { props: { tasks: [] } });
    expect(wrapper.get("h1").text()).toBe("Workflow tasks");
    const action = wrapper.get("button");
    expect(action.text()).toBe("Collect reference images");
    await action.trigger("click");
    expect(wrapper.emitted("navigate")).toEqual([["references"]]);
  });
});
