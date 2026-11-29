import { mount } from "@vue/test-utils";
import { nextTick } from "vue";
import { describe, expect, it } from "vitest";

import { setLocale } from "../i18n";
import type { AdapterDescriptor, RuntimeHealth } from "../lib/runtimeClient";
import OverviewView from "./OverviewView.vue";

const browser: AdapterDescriptor = {
  adapter_id: "browser",
  name: "Browser",
  version: "0.1.0",
  description: "Playwright-based browser connector for reference-image collection.",
  capabilities: [
    {
      name: "collect_reference_images",
      description: "Search the web for reference images and return candidate URLs.",
      risk: "moderate",
      scope: "browser:control",
      requires_confirmation: false,
    },
  ],
};

const health: RuntimeHealth = {
  state: "ok",
  version: "0.0.1",
  uptime_seconds: 1234.5,
  schema_version: 3,
  database_path: "C:/workspace/deskweave.db",
  components: [
    {
      name: "events",
      state: "ok",
      detail: "1234 subscriber(s)",
      detail_code: "event_subscribers",
      detail_params: { count: 1234 },
    },
    {
      name: "permissions",
      state: "ok",
      detail: "policy active",
      detail_code: "policy_active",
      detail_params: {},
    },
  ],
  adapters: [],
};

describe("localised runtime overview", () => {
  it("translates built-in metadata and parameterised health without changing identifiers", () => {
    setLocale("zh-CN", { persist: false });
    const wrapper = mount(OverviewView, { props: { health, adapters: [browser] } });
    expect(wrapper.text()).toContain("浏览器");
    expect(wrapper.text()).toContain("采集参考图");
    expect(wrapper.text()).toContain("事件总线");
    expect(wrapper.text()).toContain("1,234 个订阅者");
    expect(wrapper.text()).toContain("权限策略已启用");
    expect(wrapper.text()).not.toContain("Playwright-based browser connector");
    expect(wrapper.get('[data-capability="collect_reference_images"]').attributes("title")).toBe(
      "collect_reference_images",
    );
    expect(wrapper.text()).toContain("C:/workspace/deskweave.db");
    expect(browser.name).toBe("Browser");
    expect(health.components[0]?.detail).toBe("1234 subscriber(s)");
  });

  it("relabels already-loaded runtime information when the locale changes", async () => {
    const wrapper = mount(OverviewView, { props: { health, adapters: [browser] } });
    expect(wrapper.text()).toContain("1,234 subscribers");
    setLocale("zh-CN", { persist: false });
    await nextTick();
    expect(wrapper.text()).toContain("1,234 个订阅者");
    expect(wrapper.text()).toContain("权限策略已启用");
  });

  it("keeps third-party metadata readable without exposing missing translation keys", () => {
    setLocale("zh-CN", { persist: false });
    const custom = {
      ...browser,
      adapter_id: "custom-tool",
      name: "Storyboard helper",
      description: "A description supplied by this plugin.",
    };
    const wrapper = mount(OverviewView, { props: { health: null, adapters: [custom] } });
    expect(wrapper.text()).toContain("Storyboard helper");
    expect(wrapper.text()).toContain("A description supplied by this plugin.");
    expect(wrapper.text()).not.toContain("adapters.builtins");
  });

  it("provides a localised status and accessible diagnostics for older health payloads", () => {
    setLocale("zh-CN", { persist: false });
    const legacy = {
      ...health,
      components: [{ name: "events", state: "ok", detail: "17 subscriber(s)" }],
    };
    const wrapper = mount(OverviewView, { props: { health: legacy, adapters: [] } });
    const component = wrapper.get('[data-component="events"]');
    expect(component.get("summary").text()).toBe("详细信息");
    expect(component.get("details").text()).toContain("17 subscriber(s)");
    expect(component.text()).toContain("正常");
    expect(component.get("details").attributes("open")).toBeUndefined();
  });
});
