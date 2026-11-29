import { mount } from "@vue/test-utils";
import { nextTick } from "vue";
import { describe, expect, it } from "vitest";

import { setLocale } from "../i18n";
import type { ArtifactView } from "../lib/runtimeClient";
import ReferenceCard from "./ReferenceCard.vue";

const artifact: ArtifactView = {
  artifact_id: "art_1",
  kind: "image",
  media_type: "image/png",
  size_bytes: 2 * 1024 ** 3,
  metadata: { title: "Storyboard shot 3", width: 2048, height: 1024 },
  created_at: "2026-10-20T10:00:00Z",
};

describe("localised reference metadata", () => {
  it("uses appropriate size units and localised numbers while preserving user titles", async () => {
    const wrapper = mount(ReferenceCard, { props: { artifact, selected: false } });
    expect(wrapper.text()).toContain("2 GB");
    expect(wrapper.text()).toContain("2,048 × 1,024");
    expect(wrapper.attributes("aria-label")).toBe("Select Storyboard shot 3");
    setLocale("zh-CN", { persist: false });
    await nextTick();
    expect(wrapper.attributes("aria-label")).toBe("选择 Storyboard shot 3");
    expect(wrapper.text()).toContain("Storyboard shot 3");
    expect(wrapper.text()).toContain("2 GB");
  });

  it("does not present an invalid file size as a real negative byte count", () => {
    setLocale("zh-CN", { persist: false });
    const wrapper = mount(ReferenceCard, {
      props: { artifact: { ...artifact, size_bytes: -1 }, selected: false },
    });
    expect(wrapper.text()).toContain("大小未知");
    expect(wrapper.text()).not.toContain("-1 B");
  });
});
