import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { setLocale } from "../i18n";
import {
  fetchPlugins,
  importPlugin,
  RuntimeApiError,
  uninstallPlugin,
  type PluginView,
} from "../lib/runtimeClient";
import PluginsView from "./PluginsView.vue";

vi.mock("../lib/runtimeClient", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../lib/runtimeClient")>();
  return {
    ...actual,
    fetchPlugins: vi.fn(),
    importPlugin: vi.fn(),
    uninstallPlugin: vi.fn(),
  };
});

beforeEach(() => {
  setLocale("en-US", { persist: false });
  delete (window as unknown as Record<string, unknown>).__TAURI_INTERNALS__;
  vi.mocked(fetchPlugins)
    .mockReset()
    .mockRejectedValue(
      new RuntimeApiError(
        { code: "plugin_integrity", message: "module changed after approval" },
        422,
      ),
    );
  vi.mocked(uninstallPlugin).mockReset();
  vi.mocked(importPlugin).mockReset();
});

describe("localised plugin errors", () => {
  it("imports from the native chooser without exposing a folder path to the webview", async () => {
    const plugin = {
      plugin_id: "example",
      name: "Example plugin",
      description: "A third-party plugin.",
      version: "1.0.0",
      interface_version: 1,
      state: "installed",
      pin_state: "installed",
      sha256: null,
      approved_sha256: null,
      requested_capabilities: [],
      approved_capabilities: [],
      capability_catalog: {},
      input_schema: {},
      output_schema: {},
      approval_in_force: false,
      active_this_session: false,
      drift: null,
      publisher_verified: false,
      last_event: null,
    } satisfies PluginView;
    vi.stubGlobal("__TAURI_INTERNALS__", { invoke: vi.fn() });
    vi.mocked(fetchPlugins).mockResolvedValue({
      plugins: [],
      publisher_verification: "content_only",
    });
    vi.mocked(importPlugin).mockResolvedValue({ plugin });

    const wrapper = mount(PluginsView);
    await flushPromises();

    expect(wrapper.find("input").exists()).toBe(false);
    await wrapper.get("button").trigger("click");
    await flushPromises();

    expect(importPlugin).toHaveBeenCalledWith("Import a WASM plugin");
    expect(wrapper.text()).toContain("Example plugin");
  });

  it("retranslates the explanation while keeping the runtime diagnostic in closed details", async () => {
    const wrapper = mount(PluginsView);
    await flushPromises();

    expect(wrapper.get(".state--error p").text()).toBe(
      "The plugin content failed an integrity check.",
    );
    const details = wrapper.get(".state--error details");
    expect(details.attributes("open")).toBeUndefined();
    expect(details.text()).toContain("plugin_integrity: module changed after approval");

    setLocale("zh-CN", { persist: false });
    await flushPromises();

    expect(wrapper.get(".state--error p").text()).toBe("插件内容未通过完整性检查。");
    expect(wrapper.get(".state--error details").text()).toContain(
      "plugin_integrity: module changed after approval",
    );
  });

  it("uses a translated fallback for an unfamiliar runtime plugin state", async () => {
    const plugin = {
      plugin_id: "example",
      name: "Example plugin",
      description: "A third-party plugin.",
      version: "1.0.0",
      interface_version: 1,
      state: "future_state",
      pin_state: "installed",
      sha256: null,
      approved_sha256: null,
      requested_capabilities: [],
      approved_capabilities: [],
      capability_catalog: {},
      input_schema: {},
      output_schema: {},
      approval_in_force: false,
      active_this_session: false,
      drift: null,
      publisher_verified: false,
      last_event: null,
    } satisfies PluginView;
    vi.mocked(fetchPlugins).mockResolvedValue({
      plugins: [plugin],
      publisher_verification: "content_only",
    });

    const wrapper = mount(PluginsView);
    await flushPromises();

    expect(wrapper.get(".plugin-state").text()).toBe("Unknown state");
    setLocale("zh-CN", { persist: false });
    await flushPromises();
    expect(wrapper.get(".plugin-state").text()).toBe("未知状态");
    expect(wrapper.text()).toContain("A third-party plugin.");
  });

  it("localises plugin action errors and keeps their diagnostics separate", async () => {
    const plugin = {
      plugin_id: "example",
      name: "Example plugin",
      description: "A third-party plugin.",
      version: "1.0.0",
      interface_version: 1,
      state: "installed",
      pin_state: "installed",
      sha256: null,
      approved_sha256: null,
      requested_capabilities: [],
      approved_capabilities: [],
      capability_catalog: {},
      input_schema: {},
      output_schema: {},
      approval_in_force: false,
      active_this_session: false,
      drift: null,
      publisher_verified: false,
      last_event: null,
    } satisfies PluginView;
    vi.mocked(fetchPlugins).mockResolvedValue({
      plugins: [plugin],
      publisher_verification: "content_only",
    });
    vi.mocked(uninstallPlugin).mockRejectedValue(
      new RuntimeApiError({ code: "plugin_lifecycle", message: "plugin has an active call" }, 409),
    );

    const wrapper = mount(PluginsView);
    await flushPromises();
    await wrapper.get("button.danger").trigger("click");
    await flushPromises();

    expect(wrapper.get(".error span").text()).toBe(
      "This plugin action is not allowed in its current state.",
    );
    expect(wrapper.get(".error details").text()).toContain(
      "plugin_lifecycle: plugin has an active call",
    );
    setLocale("zh-CN", { persist: false });
    await flushPromises();
    expect(wrapper.get(".error span").text()).toBe("插件当前状态不允许此操作。");
  });

  it("keeps the plugin status badge out of the shared state component class", async () => {
    vi.mocked(fetchPlugins).mockResolvedValue({
      plugins: [],
      publisher_verification: "content_only",
    });

    const empty = mount(PluginsView);
    await flushPromises();

    // Scoped styles from this view reach a child component's root element, so a
    // `.state` badge rule here would deform EmptyState/LoadingState/ErrorState.
    expect(empty.find(".state--empty").exists()).toBe(true);
    expect(empty.find(".plugin-state").exists()).toBe(false);

    const source = readFileSync(
      resolve(dirname(fileURLToPath(import.meta.url)), "PluginsView.vue"),
      "utf8",
    );
    expect(source).toMatch(/\.plugin-state\s*\{/);
    expect(source).not.toMatch(/^\s*\.state\s*\{/m);
    expect(source).not.toContain('class="state"');
  });
});
