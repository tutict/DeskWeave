/** Localised presentation of language-neutral runtime records. */
import type {
  AdapterDescriptor,
  Capability,
  ComponentHealth,
  TaskRecord,
} from "../lib/runtimeClient";
import { i18n, statusLabel, translateMessage } from "./index";
import enUS from "./locales/en-US";

type TextPart = "name" | "description";
const IDENTIFIER = /^[a-z][a-z0-9_-]*$/;

/** Dynamic identifiers may only resolve catalog-owned string leaves. */
function messageExists(key: string): boolean {
  let node: unknown = enUS;
  for (const part of key.split(".")) {
    if (!node || typeof node !== "object" || !Object.hasOwn(node, part)) return false;
    node = (node as Record<string, unknown>)[part];
  }
  return typeof node === "string" && i18n.global.te(key);
}

function messageOr(key: string, fallback: string): string {
  return messageExists(key) ? translateMessage(key) : fallback;
}

export function adapterText(adapter: AdapterDescriptor, part: TextPart): string {
  if (!IDENTIFIER.test(adapter.adapter_id)) return adapter[part];
  return messageOr(`adapters.builtins.${adapter.adapter_id}.${part}`, adapter[part]);
}

export function capabilityText(adapterId: string, capability: Capability, part: TextPart): string {
  if (!IDENTIFIER.test(adapterId) || !IDENTIFIER.test(capability.name)) return capability[part];
  return messageOr(
    `adapters.builtins.${adapterId}.capabilities.${capability.name}.${part}`,
    capability[part],
  );
}

export function componentLabel(name: string): string {
  return IDENTIFIER.test(name) ? messageOr(`runtime.components.${name}`, name) : name;
}

export function componentPresentation(component: ComponentHealth): {
  message: string;
  diagnostic: string | null;
} {
  const code = component.detail_code;
  const params = component.detail_params ?? {};
  const required =
    code === "event_subscribers"
      ? ["count"]
      : code === "recovery_completed"
        ? ["count", "failed"]
        : [];
  const validParams = required.every(
    (name) => Number.isInteger(params[name]) && params[name]! >= 0,
  );
  if (
    !code ||
    !IDENTIFIER.test(code) ||
    !messageExists(`runtime.messages.${code}`) ||
    !validParams
  ) {
    return { message: statusLabel(component.state), diagnostic: component.detail || null };
  }

  const named: Record<string, string> = {};
  for (const name of required) named[name] = i18n.global.n(params[name]!, "integer");
  return {
    message: translateMessage(`runtime.messages.${code}`, named, params.count),
    diagnostic:
      component.state !== "ok" || code === "recovery_completed" ? component.detail || null : null,
  };
}

export function recoveryActionLabel(action: string): string {
  return IDENTIFIER.test(action)
    ? messageOr(
        `runtime.recoveryActions.${action}`,
        translateMessage("runtime.recoveryActions.unknown"),
      )
    : translateMessage("runtime.recoveryActions.unknown");
}

export function connectionLabel(source: "http" | "tauri"): string {
  return translateMessage(`app.connection.${source}`);
}

/** Only the workflow's exact generated name is relabelled; user names are data. */
export function taskName(task: TaskRecord): string {
  const query = task.result?.query;
  if (typeof query !== "string" || task.name !== `Collect reference images: ${query}`)
    return task.name;
  return translateMessage("tasks.referenceName", { query });
}
