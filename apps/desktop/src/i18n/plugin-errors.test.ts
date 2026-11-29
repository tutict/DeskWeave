import { beforeEach, describe, expect, it } from "vitest";

import { setLocale } from "./index";
import { appErrorMessage, toAppError } from "./errors";
import { RuntimeApiError } from "../lib/runtimeClient";

const pluginErrors = [
  ["plugin_error", "The plugin operation failed.", "插件操作失败。"],
  ["plugin_not_found", "The plugin could not be found.", "找不到该插件。"],
  ["plugin_malformed", "The plugin module is invalid or incomplete.", "插件模块无效或不完整。"],
  [
    "plugin_abi_mismatch",
    "The plugin uses an interface version this host does not support.",
    "插件使用的接口版本与此宿主不兼容。",
  ],
  [
    "plugin_invalid_input",
    "The input does not match the plugin's declared schema.",
    "输入内容与插件声明的结构不匹配。",
  ],
  [
    "plugin_invalid_output",
    "The plugin returned output that does not match its declared schema.",
    "插件返回的内容与其声明的结构不匹配。",
  ],
  ["plugin_timeout", "The plugin exceeded its execution time limit.", "插件运行超时。"],
  [
    "plugin_trapped",
    "The plugin stopped because it encountered a runtime error.",
    "插件发生运行错误，已停止执行。",
  ],
  [
    "plugin_resource_exhausted",
    "The plugin exceeded its allowed computing resources.",
    "插件超出了允许使用的计算资源。",
  ],
  [
    "plugin_capability_undeclared",
    "The plugin tried to use a host capability it did not declare.",
    "插件尝试使用未在清单中声明的宿主能力。",
  ],
  [
    "plugin_capability_denied",
    "The plugin is not approved to use this host capability.",
    "此插件未获准使用该宿主能力。",
  ],
  [
    "plugin_host_error",
    "A host capability failed while the plugin was running.",
    "插件运行期间，宿主能力执行失败。",
  ],
  [
    "plugin_integrity",
    "The plugin content failed an integrity check.",
    "插件内容未通过完整性检查。",
  ],
  [
    "plugin_install",
    "The plugin could not be installed because its version or manifest conflicts with the existing record.",
    "插件版本或清单与现有记录冲突，无法安装。",
  ],
  ["plugin_not_approved", "This plugin has not been approved to run.", "此插件尚未获准运行。"],
  [
    "plugin_lifecycle",
    "This plugin action is not allowed in its current state.",
    "插件当前状态不允许此操作。",
  ],
  [
    "plugin_store_locked",
    "Another process is using the plugin approval store.",
    "另一个进程正在使用插件审批存储。",
  ],
] as const;

beforeEach(() => {
  setLocale("en-US", { persist: false });
});

describe("localised WASM plugin errors", () => {
  it.each(pluginErrors)("explains %s in both supported languages", (code, english, chinese) => {
    const error = toAppError(new RuntimeApiError({ code, message: "diagnostic" }));
    expect(appErrorMessage(error)).toContain(english);

    setLocale("zh-CN", { persist: false });
    expect(appErrorMessage(error)).toContain(chinese);
  });
});
