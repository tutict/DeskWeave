import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";

vi.mock("./runtimeClient", async (importOriginal) => {
  const actual = await importOriginal<typeof import("./runtimeClient")>();
  return {
    ...actual,
    fetchHealth: vi.fn(),
    fetchAdapters: vi.fn(),
    fetchTasks: vi.fn(),
  };
});

import {
  fetchAdapters,
  fetchHealth,
  fetchTasks,
  RuntimeUnavailableError,
  type AdapterDescriptor,
  type RuntimeHealth,
  type TaskRecord,
} from "./runtimeClient";
import { useRuntime } from "./useRuntime";

const fetchHealthMock = fetchHealth as Mock;
const fetchAdaptersMock = fetchAdapters as Mock;
const fetchTasksMock = fetchTasks as Mock;

function health(uptime = 12.5): RuntimeHealth {
  return {
    state: "ok",
    version: "0.0.1",
    uptime_seconds: uptime,
    schema_version: 3,
    database_path: "C:/data/deskweave.db",
    components: [],
    adapters: [],
  };
}

function task(taskId: string, status = "running"): TaskRecord {
  return {
    task_id: taskId,
    run_id: `run_${taskId}`,
    name: `Task ${taskId}`,
    status,
    created_at: "2026-10-20T10:00:00Z",
    updated_at: "2026-10-20T10:01:05Z",
    result: {},
  };
}

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

function stubResolved(tasks: TaskRecord[] = [], uptime = 12.5): void {
  fetchHealthMock.mockResolvedValue(health(uptime));
  fetchAdaptersMock.mockResolvedValue({ adapters: [] as AdapterDescriptor[] });
  fetchTasksMock.mockResolvedValue({ tasks });
}

beforeEach(() => {
  vi.clearAllMocks();
});

describe("useRuntime", () => {
  it("loads runtime state and reports ready with the fetched data", async () => {
    stubResolved([task("task_1")], 42);
    const runtime = useRuntime();

    expect(runtime.state.value).toBe("loading");
    expect(runtime.refreshing.value).toBe(false);

    await runtime.refresh();

    expect(runtime.state.value).toBe("ready");
    expect(runtime.refreshing.value).toBe(false);
    expect(runtime.health.value?.uptime_seconds).toBe(42);
    expect(runtime.tasks.value.map((item) => item.task_id)).toEqual(["task_1"]);
  });

  it("keeps the current screen mounted while a background refresh is in flight", async () => {
    stubResolved([task("task_old")], 10);
    const runtime = useRuntime();
    await runtime.refresh();

    const healthGate = deferred<RuntimeHealth>();
    const adaptersGate = deferred<{ adapters: AdapterDescriptor[] }>();
    const tasksGate = deferred<{ tasks: TaskRecord[] }>();
    fetchHealthMock.mockReturnValueOnce(healthGate.promise);
    fetchAdaptersMock.mockReturnValueOnce(adaptersGate.promise);
    fetchTasksMock.mockReturnValueOnce(tasksGate.promise);

    const pending = runtime.refresh({ background: true });

    // Still showing the previous data, no loading placeholder.
    expect(runtime.state.value).toBe("ready");
    expect(runtime.refreshing.value).toBe(true);
    expect(runtime.tasks.value.map((item) => item.task_id)).toEqual(["task_old"]);

    healthGate.resolve(health(20));
    adaptersGate.resolve({ adapters: [] });
    tasksGate.resolve({ tasks: [task("task_new")] });
    await pending;

    expect(runtime.state.value).toBe("ready");
    expect(runtime.refreshing.value).toBe(false);
    expect(runtime.health.value?.uptime_seconds).toBe(20);
    expect(runtime.tasks.value.map((item) => item.task_id)).toEqual(["task_new"]);
  });

  it("treats an explicit refresh as a loading pass even when data exists", async () => {
    stubResolved([], 10);
    const runtime = useRuntime();
    await runtime.refresh();

    const gate = deferred<{ tasks: TaskRecord[] }>();
    fetchTasksMock.mockReturnValueOnce(gate.promise);

    const pending = runtime.refresh();
    expect(runtime.state.value).toBe("loading");
    expect(runtime.refreshing.value).toBe(true);

    gate.resolve({ tasks: [] });
    await pending;
    expect(runtime.state.value).toBe("ready");
  });

  it("ignores a slow earlier response once a newer refresh has started", async () => {
    stubResolved([], 0);
    const runtime = useRuntime();
    await runtime.refresh();

    const slowHealth = deferred<RuntimeHealth>();
    const slowAdapters = deferred<{ adapters: AdapterDescriptor[] }>();
    const slowTasks = deferred<{ tasks: TaskRecord[] }>();
    fetchHealthMock.mockReturnValueOnce(slowHealth.promise);
    fetchAdaptersMock.mockReturnValueOnce(slowAdapters.promise);
    fetchTasksMock.mockReturnValueOnce(slowTasks.promise);

    const slow = runtime.refresh({ background: true });

    fetchHealthMock.mockResolvedValue(health(50));
    fetchAdaptersMock.mockResolvedValue({ adapters: [] });
    fetchTasksMock.mockResolvedValue({ tasks: [task("task_newer", "succeeded")] });
    const fast = runtime.refresh({ background: true });
    await fast;

    expect(runtime.tasks.value.map((item) => item.task_id)).toEqual(["task_newer"]);

    slowHealth.resolve(health(1));
    slowAdapters.resolve({ adapters: [] });
    slowTasks.resolve({ tasks: [task("task_stale", "running")] });
    await slow;

    expect(runtime.tasks.value.map((item) => item.task_id)).toEqual(["task_newer"]);
    expect(runtime.health.value?.uptime_seconds).toBe(50);
    expect(runtime.state.value).toBe("ready");
    expect(runtime.refreshing.value).toBe(false);
  });

  it("ignores a stale failure after a newer refresh has already succeeded", async () => {
    stubResolved([], 0);
    const runtime = useRuntime();
    await runtime.refresh();

    const slowHealth = deferred<RuntimeHealth>();
    const slowAdapters = deferred<{ adapters: AdapterDescriptor[] }>();
    const slowTasks = deferred<{ tasks: TaskRecord[] }>();
    fetchHealthMock.mockReturnValueOnce(slowHealth.promise);
    fetchAdaptersMock.mockReturnValueOnce(slowAdapters.promise);
    fetchTasksMock.mockReturnValueOnce(slowTasks.promise);

    const slow = runtime.refresh({ background: true });

    fetchHealthMock.mockResolvedValue(health(50));
    fetchAdaptersMock.mockResolvedValue({ adapters: [] });
    fetchTasksMock.mockResolvedValue({ tasks: [task("task_newer", "succeeded")] });
    const fast = runtime.refresh({ background: true });
    await fast;

    slowHealth.reject(new Error("offline"));
    slowAdapters.resolve({ adapters: [] });
    slowTasks.resolve({ tasks: [] });
    await slow;

    expect(runtime.state.value).toBe("ready");
    expect(runtime.error.value).toBeNull();
    expect(runtime.tasks.value.map((item) => item.task_id)).toEqual(["task_newer"]);
  });

  it("surfaces a structured error when the runtime becomes unreachable", async () => {
    fetchHealthMock.mockRejectedValueOnce(new RuntimeUnavailableError("runtime is not running"));
    fetchAdaptersMock.mockResolvedValueOnce({ adapters: [] });
    fetchTasksMock.mockResolvedValueOnce({ tasks: [] });
    const runtime = useRuntime();

    await runtime.refresh();

    expect(runtime.state.value).toBe("error");
    expect(runtime.error.value).not.toBeNull();
    expect(runtime.refreshing.value).toBe(false);
  });
});
