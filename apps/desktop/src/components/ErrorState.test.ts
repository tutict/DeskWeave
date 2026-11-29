import { mount } from "@vue/test-utils";
import { nextTick } from "vue";
import { describe, expect, it } from "vitest";

import { setLocale } from "../i18n";
import ErrorState from "./ErrorState.vue";

describe("localised error diagnostics", () => {
  it("keeps raw diagnostics in a closed disclosure with a label that follows language changes", async () => {
    const wrapper = mount(ErrorState, {
      props: { message: "The local runtime is unavailable.", detail: "connection refused: 8787" },
    });
    expect(wrapper.find("details").exists()).toBe(true);
    expect(wrapper.get("summary").text()).toBe("Details");
    expect(wrapper.get("details").attributes("open")).toBeUndefined();
    expect(wrapper.get("details").text()).toContain("connection refused: 8787");
    setLocale("zh-CN", { persist: false });
    await nextTick();
    expect(wrapper.get("summary").text()).toBe("详细信息");
    await wrapper.get("button").trigger("click");
    expect(wrapper.emitted("retry")).toHaveLength(1);
  });
});
