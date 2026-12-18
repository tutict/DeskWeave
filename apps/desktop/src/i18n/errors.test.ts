import { beforeEach, describe, expect, it } from "vitest";

import { RuntimeApiError, RuntimeUnavailableError } from "../lib/runtimeClient";
import { appErrorMessage, taskErrorText, toAppError } from "./errors";
import { setLocale } from "./index";

beforeEach(() => {
  setLocale("en-US", { persist: false });
});

describe("toAppError", () => {
  it("classifies a transport failure as unavailable", () => {
    const error = toAppError(new RuntimeUnavailableError("could not reach the runtime"));
    expect(error).toMatchObject({ kind: "unavailable", code: null });
    expect(error.detail).toContain("could not reach the runtime");
  });

  it("keeps the stable code of a runtime rejection", () => {
    const error = toAppError(
      new RuntimeApiError({ code: "permission_denied", message: "not yours" }, 403),
    );
    expect(error).toMatchObject({ kind: "api", code: "permission_denied" });
  });

  it("wraps a plain Error and a non-Error without losing the text", () => {
    expect(toAppError(new Error("boom"))).toMatchObject({ kind: "unknown", detail: "boom" });
    expect(toAppError("a string failure")).toMatchObject({
      kind: "unknown",
      detail: "a string failure",
    });
  });
});

describe("appErrorMessage", () => {
  it("maps a known code to an English summary without embedding raw diagnostics", () => {
    const message = appErrorMessage(
      toAppError(
        new RuntimeApiError(
          { code: "conflict", message: "task is not awaiting confirmation" },
          409,
        ),
      ),
    );
    expect(message).toContain("The task cannot be changed in its current state.");
    expect(message).not.toContain("task is not awaiting confirmation");
  });

  it("maps the same code to a Chinese summary without an English diagnostic", () => {
    setLocale("zh-CN", { persist: false });
    const message = appErrorMessage(
      toAppError(
        new RuntimeApiError(
          { code: "conflict", message: "task is not awaiting confirmation" },
          409,
        ),
      ),
    );
    expect(message).toContain("该任务当前状态下无法修改。");
    expect(message).not.toContain("task is not awaiting confirmation");
    expect(message).not.toContain("The task cannot be changed");
  });

  it("maps bridge-synthesised and method errors to localised summaries instead of unknown codes", () => {
    for (const code of ["runtime_error", "method_not_allowed"]) {
      const error = toAppError(new RuntimeApiError({ code, message: "raw diagnostic" }, 500));
      expect(appErrorMessage(error)).not.toContain(code);
      expect(appErrorMessage(error)).not.toContain("raw diagnostic");
    }
    setLocale("zh-CN", { persist: false });
    expect(
      appErrorMessage(toAppError(new RuntimeApiError({ code: "runtime_error", message: "" }))),
    ).toBe("运行时返回了无法解析的错误响应。");
    expect(
      appErrorMessage(toAppError(new RuntimeApiError({ code: "method_not_allowed", message: "" }))),
    ).toBe("该接口不支持当前请求方法。");
  });

  it("names an unknown code instead of inventing an explanation", () => {
    const message = appErrorMessage(
      toAppError(new RuntimeApiError({ code: "some_new_code", message: "nope" })),
    );
    expect(message).toContain("some_new_code");
    expect(message).not.toContain("nope");
  });

  it("localises an unavailable runtime in both languages", () => {
    const error = toAppError(new RuntimeUnavailableError("runtime is not running"));
    expect(appErrorMessage(error)).toContain("The local runtime is unavailable.");
    setLocale("zh-CN", { persist: false });
    expect(appErrorMessage(error)).toContain("本地运行时不可用。");
    expect(appErrorMessage(error)).not.toContain("runtime is not running");
    expect(error.detail).toBe("runtime is not running");
  });

  it("never swallows an unexpected failure", () => {
    const error = toAppError(new Error("artifact file is missing"));
    const message = appErrorMessage(error);
    expect(message).toBe("An unexpected error occurred.");
    expect(error.detail).toBe("artifact file is missing");
    expect(appErrorMessage(null)).toBe("unknown error");
  });
});

describe("taskErrorText", () => {
  it("explains a task-level code from the runtime", () => {
    expect(taskErrorText("no_candidates")).toBe("No usable candidates were found.");
    setLocale("zh-CN", { persist: false });
    expect(taskErrorText("no_candidates")).toBe("没有找到可用的候选图片。");
  });

  it("explains an unknown code in the active locale instead of rendering diagnostic prose", () => {
    expect(taskErrorText("brand_new_code")).toContain("unrecognised error code (brand_new_code)");
    setLocale("zh-CN", { persist: false });
    expect(taskErrorText("brand_new_code")).toContain("未识别的错误码");
  });
});
