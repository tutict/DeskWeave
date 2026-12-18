import { mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";

import { LOCALE_STORAGE_KEY, currentLocale, resolveInitialLocale } from "../i18n";
import type { RuntimeHealth } from "../lib/runtimeClient";
import { THEME_STORAGE_KEY } from "../lib/theme";
import SettingsView from "./SettingsView.vue";

const health: RuntimeHealth = {
  state: "ok",
  version: "0.0.1",
  uptime_seconds: 12.5,
  schema_version: 3,
  database_path: "C:/data/deskweave.db",
  components: [],
  adapters: [],
};

describe("SettingsView language picker", () => {
  it("offers both languages by their native names and preselects the active one", () => {
    const wrapper = mount(SettingsView, { props: { health } });
    const select = wrapper.get("[data-test='locale-select']");

    const options = select.findAll("option").map((option) => option.text());
    expect(options).toEqual(["简体中文", "English"]);
    expect((select.element as HTMLSelectElement).value).toBe("en-US");
  });

  it("switches the interface immediately and remembers the choice", async () => {
    const wrapper = mount(SettingsView, { props: { health } });
    expect(wrapper.text()).toContain("Interface language");

    await wrapper.get("[data-test='locale-select']").setValue("zh-CN");

    // Same mounted component, no reload: the labels are already Chinese.
    expect(wrapper.text()).toContain("界面语言");
    expect(wrapper.text()).not.toContain("Interface language");
    expect(wrapper.text()).toContain("数据库");
    expect(currentLocale()).toBe("zh-CN");
    expect(localStorage.getItem(LOCALE_STORAGE_KEY)).toBe("zh-CN");
  });

  it("switches back to English", async () => {
    const wrapper = mount(SettingsView, { props: { health } });
    await wrapper.get("[data-test='locale-select']").setValue("zh-CN");
    await wrapper.get("[data-test='locale-select']").setValue("en-US");

    expect(wrapper.text()).toContain("Interface language");
    expect(currentLocale()).toBe("en-US");
    expect(localStorage.getItem(LOCALE_STORAGE_KEY)).toBe("en-US");
  });

  it("restores the remembered choice on the next start, ahead of the system language", () => {
    localStorage.setItem(LOCALE_STORAGE_KEY, "zh-CN");
    expect(resolveInitialLocale({ storage: localStorage, languages: ["en-US"] })).toBe("zh-CN");
  });

  it("falls back safely when the remembered value is corrupt", () => {
    localStorage.setItem(LOCALE_STORAGE_KEY, "klingon");
    expect(resolveInitialLocale({ storage: localStorage, languages: ["zh-CN"] })).toBe("zh-CN");

    localStorage.setItem(LOCALE_STORAGE_KEY, "klingon");
    expect(resolveInitialLocale({ storage: localStorage, languages: ["fr-FR"] })).toBe("en-US");
  });

  it("does not touch business state: the runtime facts are still the ones it was given", async () => {
    const wrapper = mount(SettingsView, { props: { health } });
    await wrapper.get("[data-test='locale-select']").setValue("zh-CN");
    expect(wrapper.text()).toContain("0.0.1");
    expect(wrapper.text()).toContain("C:/data/deskweave.db");
  });
});

describe("SettingsView appearance", () => {
  it("defaults to following the system and shows the resolved theme", () => {
    const wrapper = mount(SettingsView, { props: { health } });
    const group = wrapper.get("[data-test='theme-options']");
    expect(group.attributes("role")).toBe("radiogroup");
    expect(group.attributes("aria-label")).toBe("Appearance theme");
    expect(wrapper.get("[data-theme-choice='system']").attributes("aria-checked")).toBe("true");
    expect(wrapper.get("[data-theme-choice='light']").attributes("aria-checked")).toBe("false");
    expect(wrapper.get("[data-theme-choice='dark']").attributes("aria-checked")).toBe("false");
    expect(wrapper.text()).toContain("Following system (Dark)");
    expect(document.documentElement.dataset.theme).toBe("dark");
  });

  it("switches the palette immediately, remembers it and makes no runtime request", async () => {
    const fetchSpy = vi.fn();
    vi.stubGlobal("fetch", fetchSpy);
    try {
      const wrapper = mount(SettingsView, { props: { health } });

      await wrapper.get("[data-theme-choice='light']").trigger("click");

      expect(document.documentElement.dataset.theme).toBe("light");
      expect(localStorage.getItem(THEME_STORAGE_KEY)).toBe("light");
      expect(wrapper.get("[data-theme-choice='light']").attributes("aria-checked")).toBe("true");
      expect(wrapper.get("[data-theme-choice='system']").attributes("aria-checked")).toBe("false");
      expect(wrapper.text()).not.toContain("Following system");

      await wrapper.get("[data-theme-choice='dark']").trigger("click");

      expect(document.documentElement.dataset.theme).toBe("dark");
      expect(localStorage.getItem(THEME_STORAGE_KEY)).toBe("dark");
      expect(wrapper.get("[data-theme-choice='dark']").attributes("aria-checked")).toBe("true");
      expect(fetchSpy).not.toHaveBeenCalled();
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("returns to following the system and restores the hint", async () => {
    const wrapper = mount(SettingsView, { props: { health } });
    await wrapper.get("[data-theme-choice='light']").trigger("click");
    expect(wrapper.text()).not.toContain("Following system");

    await wrapper.get("[data-theme-choice='system']").trigger("click");

    expect(wrapper.get("[data-theme-choice='system']").attributes("aria-checked")).toBe("true");
    expect(localStorage.getItem(THEME_STORAGE_KEY)).toBe("system");
    expect(wrapper.text()).toContain("Following system (Dark)");
  });

  it("moves the selection with arrow keys inside the radiogroup", async () => {
    const wrapper = mount(SettingsView, { props: { health }, attachTo: document.body });
    try {
      const group = wrapper.get("[data-test='theme-options']");
      const system = wrapper.get("[data-theme-choice='system']");
      const light = wrapper.get("[data-theme-choice='light']");
      expect(system.attributes("tabindex")).toBe("0");
      expect(light.attributes("tabindex")).toBe("-1");

      (system.element as HTMLElement).focus();
      await group.trigger("keydown", { key: "ArrowRight" });

      expect(light.attributes("aria-checked")).toBe("true");
      expect(light.attributes("tabindex")).toBe("0");
      expect(system.attributes("tabindex")).toBe("-1");
      expect(document.documentElement.dataset.theme).toBe("light");
      expect(document.activeElement).toBe(light.element);

      await group.trigger("keydown", { key: "ArrowLeft" });
      expect(system.attributes("aria-checked")).toBe("true");
      expect(document.activeElement).toBe(system.element);
    } finally {
      wrapper.unmount();
    }
  });
});
