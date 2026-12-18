import { flushPromises, mount } from "@vue/test-utils";
import { nextTick } from "vue";
import { afterEach, beforeEach, describe, expect, it, vi, type Mock } from "vitest";

vi.mock("./lib/runtimeClient", async (importOriginal) => {
  const actual = await importOriginal<typeof import("./lib/runtimeClient")>();
  return {
    ...actual,
    connectionSource: () => "http",
    fetchHealth: vi.fn(),
    fetchAdapters: vi.fn(),
    fetchTasks: vi.fn(),
  };
});

import App from "./App.vue";
import {
  fetchAdapters,
  fetchHealth,
  fetchTasks,
  type RuntimeHealth,
  type TaskRecord,
} from "./lib/runtimeClient";

const fetchHealthMock = fetchHealth as Mock;
const fetchAdaptersMock = fetchAdapters as Mock;
const fetchTasksMock = fetchTasks as Mock;

function runtimeHealth(): RuntimeHealth {
  return {
    state: "ok",
    version: "0.0.1",
    uptime_seconds: 12.5,
    schema_version: 3,
    database_path: "C:/data/deskweave.db",
    components: [],
    adapters: [],
  };
}

function task(taskId: string, status: string): TaskRecord {
  return {
    task_id: taskId,
    run_id: `run_${taskId}`,
    name: "Storyboard shot 3",
    status,
    created_at: "2026-10-20T10:00:00Z",
    updated_at: "2026-10-20T10:01:05Z",
    result: {},
  };
}

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((res) => {
    resolve = res;
  });
  return { promise, resolve };
}

beforeEach(() => {
  vi.resetAllMocks();
  fetchHealthMock.mockImplementation(async () => runtimeHealth());
  fetchAdaptersMock.mockImplementation(async () => ({ adapters: [] }));
  fetchTasksMock.mockImplementation(async () => ({ tasks: [] }));
});

afterEach(() => {
  vi.useRealTimers();
});

describe("runtime data freshness in the shell", () => {
  it("re-reads runtime state when Tasks is opened, showing tasks created after startup", async () => {
    fetchTasksMock
      .mockResolvedValueOnce({ tasks: [] })
      .mockResolvedValueOnce({ tasks: [task("task_1", "running")] });
    const wrapper = mount(App);
    await flushPromises();
    expect(fetchTasksMock).toHaveBeenCalledTimes(1);

    await wrapper.findAll(".nav-item")[1]!.trigger("click");
    await flushPromises();

    expect(fetchTasksMock).toHaveBeenCalledTimes(2);
    expect(wrapper.text()).toContain("Storyboard shot 3");
    expect(wrapper.text()).toContain("Running");
    expect(wrapper.text()).not.toContain("No workflow tasks yet");
    wrapper.unmount();
  });

  it("keeps the Tasks screen rendered instead of flashing loading while re-reading", async () => {
    const wrapper = mount(App);
    await flushPromises();

    const gate = deferred<{ tasks: TaskRecord[] }>();
    fetchTasksMock.mockReturnValueOnce(gate.promise);
    await wrapper.findAll(".nav-item")[1]!.trigger("click");
    await nextTick();

    // The re-read is still pending, yet the screen is usable (old data, no spinner screen).
    expect(fetchTasksMock).toHaveBeenCalledTimes(2);
    expect(wrapper.find(".state--loading").exists()).toBe(false);
    expect(wrapper.text()).toContain("No workflow tasks yet");

    gate.resolve({ tasks: [task("task_2", "succeeded")] });
    await flushPromises();

    expect(wrapper.text()).toContain("Storyboard shot 3");
    expect(wrapper.text()).toContain("Succeeded");
    wrapper.unmount();
  });

  it("polls while a visible task is still running and stops once it settles", async () => {
    vi.useFakeTimers({ toFake: ["setInterval", "clearInterval"] });
    fetchTasksMock
      .mockResolvedValueOnce({ tasks: [] })
      .mockResolvedValueOnce({ tasks: [task("task_run", "running")] })
      .mockResolvedValueOnce({ tasks: [task("task_run", "succeeded")] });
    const wrapper = mount(App);
    await flushPromises();

    await wrapper.findAll(".nav-item")[1]!.trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("Running");
    expect(fetchTasksMock).toHaveBeenCalledTimes(2);

    await vi.advanceTimersByTimeAsync(2000);
    await flushPromises();
    expect(fetchTasksMock).toHaveBeenCalledTimes(3);
    expect(wrapper.text()).toContain("Succeeded");
    expect(wrapper.text()).not.toContain("Running");

    await vi.advanceTimersByTimeAsync(6000);
    await flushPromises();
    expect(fetchTasksMock).toHaveBeenCalledTimes(3);
    wrapper.unmount();
  });

  it.each([
    ["window focus", () => window.dispatchEvent(new Event("focus"))],
    ["document becoming visible", () => document.dispatchEvent(new Event("visibilitychange"))],
  ])("re-reads on %s so changes made outside the app show up", async (_label, fire) => {
    const wrapper = mount(App);
    await flushPromises();
    await wrapper.findAll(".nav-item")[1]!.trigger("click");
    await flushPromises();
    expect(fetchTasksMock).toHaveBeenCalledTimes(2);

    fetchTasksMock.mockResolvedValueOnce({ tasks: [task("task_focus", "succeeded")] });
    fire();
    await flushPromises();

    expect(fetchTasksMock).toHaveBeenCalledTimes(3);
    expect(wrapper.text()).toContain("Storyboard shot 3");
    wrapper.unmount();
  });

  it("shows busy feedback on Refresh without blanking the page, then returns to idle", async () => {
    const wrapper = mount(App);
    await flushPromises();

    const gate = deferred<{ tasks: TaskRecord[] }>();
    fetchTasksMock.mockReturnValueOnce(gate.promise);
    await wrapper.get(".refresh").trigger("click");
    await nextTick();

    const button = wrapper.get(".refresh");
    expect(button.attributes("disabled")).toBeDefined();
    expect(button.attributes("aria-busy")).toBe("true");
    expect(button.text()).toBe("Refreshing…");
    expect(wrapper.find(".state--loading").exists()).toBe(false);
    expect(wrapper.text()).toContain("Runtime health");

    gate.resolve({ tasks: [] });
    await flushPromises();

    expect(button.attributes("disabled")).toBeUndefined();
    expect(button.attributes("aria-busy")).toBe("false");
    expect(button.text()).toBe("Refresh");
    expect(wrapper.text()).toContain("Runtime health");
    wrapper.unmount();
  });
});
