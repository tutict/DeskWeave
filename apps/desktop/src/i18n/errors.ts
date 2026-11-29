import { RuntimeApiError, RuntimeUnavailableError } from "../lib/runtimeClient";
import { i18n, translateMessage } from "./index";
import enUS from "./locales/en-US";

/**
 * A failure captured for display.
 *
 * Errors are kept *structured* instead of as pre-rendered strings: the message is
 * produced during render, so switching language re-renders a visible error in the
 * new language too.
 *
 * `detail` is the transport/runtime diagnostic (HTTP status, the server's own
 * sentence, a URL). It is intentionally not translated: it is evidence, and it is
 * what the user pastes into a bug report.
 */
export type AppErrorKind = "unavailable" | "api" | "unknown";

export interface AppError {
  kind: AppErrorKind;
  /** Stable machine code from the runtime, when there is one. */
  code: string | null;
  detail: string;
}

export function toAppError(caught: unknown): AppError {
  if (caught instanceof RuntimeUnavailableError) {
    return { kind: "unavailable", code: null, detail: caught.message };
  }
  if (caught instanceof RuntimeApiError) {
    return { kind: "api", code: caught.code, detail: caught.message };
  }
  if (caught instanceof Error) {
    return { kind: "unknown", code: null, detail: caught.message };
  }
  return { kind: "unknown", code: null, detail: String(caught) };
}

function codeText(code: string): string | null {
  const key = `errors.codes.${code}`;
  return Object.hasOwn(enUS.errors.codes, code) && i18n.global.te(key)
    ? translateMessage(key)
    : null;
}

/**
 * Localised text for a captured error.
 *
 * Order of work: a known code maps to a sentence; an unknown code falls back to a
 * generic sentence that names the code. Diagnostics are rendered separately by
 * ``TechnicalDetails`` so they do not replace a localised explanation.
 */
export function appErrorMessage(error: AppError | null): string {
  if (!error) return translateMessage("common.unknownError");

  if (error.kind === "unavailable") {
    return translateMessage("errors.unavailable");
  }

  if (error.kind === "api" && error.code) {
    return codeText(error.code) ?? translateMessage("errors.codeUnknown", { code: error.code });
  }

  return translateMessage("errors.unknown");
}

/**
 * Localised text for a task-level failure stored in `task.error`.
 *
 * Known codes are explained in the active language. An unknown code has no
 * trustworthy explanation, so a localised fallback names its code. The original
 * message stays available as diagnostics.
 */
export function taskErrorText(code: string): string {
  return codeText(code) ?? translateMessage("errors.codeUnknown", { code });
}

export function appErrorDetails(error: AppError | null | undefined): string | null {
  if (!error) return null;
  return error.code ? `${error.code}: ${error.detail}` : error.detail || null;
}
