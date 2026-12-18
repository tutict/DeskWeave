import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";

import StatusBadge from "./StatusBadge.vue";

describe("StatusBadge", () => {
  it("keeps the protocol value on data-status while localising the label", () => {
    const wrapper = mount(StatusBadge, { props: { status: "waiting_for_confirmation" } });
    expect(wrapper.attributes("data-status")).toBe("waiting_for_confirmation");
    expect(wrapper.attributes("title")).toBe("waiting_for_confirmation");
    expect(wrapper.text()).toBe("Awaiting confirmation");
  });

  it("distinguishes waiting for confirmation from background work", () => {
    const waiting = mount(StatusBadge, { props: { status: "waiting_for_confirmation" } });
    const running = mount(StatusBadge, { props: { status: "running" } });
    const pending = mount(StatusBadge, { props: { status: "pending" } });
    const degraded = mount(StatusBadge, { props: { status: "degraded" } });

    expect(waiting.classes()).toContain("badge--accent");
    expect(waiting.classes()).not.toContain("badge--pulse");
    for (const badge of [running, pending, degraded]) {
      expect(badge.classes()).toContain("badge--warn");
      expect(badge.classes()).toContain("badge--pulse");
    }
  });

  it("maps terminal and neutral states to their own tones", () => {
    const cases: [string, string][] = [
      ["ok", "badge--ok"],
      ["connected", "badge--ok"],
      ["succeeded", "badge--ok"],
      ["failed", "badge--error"],
      ["error", "badge--error"],
      ["cancelled", "badge--neutral"],
      ["unknown", "badge--neutral"],
      ["future_state", "badge--neutral"],
    ];
    for (const [status, expected] of cases) {
      const wrapper = mount(StatusBadge, { props: { status } });
      expect(wrapper.classes(), status).toContain(expected);
      expect(wrapper.classes(), status).not.toContain("badge--pulse");
    }
  });
});
