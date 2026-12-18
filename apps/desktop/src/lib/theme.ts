/**
 * Theme preference and DOM application.
 *
 * Mirrors locale.ts: pure functions over plain inputs so the resolution rules
 * can be tested without a DOM, plus a tiny reactive layer consumed by the
 * settings screen. `public/theme-init.js` applies the same rules before the
 * first paint; keep both in sync.
 */
import { readonly, ref } from "vue";

export const THEME_PREFERENCES = ["system", "light", "dark"] as const;

export type ThemePreference = (typeof THEME_PREFERENCES)[number];
export type ResolvedTheme = "light" | "dark";

export const THEME_STORAGE_KEY = "deskweave.theme";
export const DEFAULT_THEME_PREFERENCE: ThemePreference = "system";

export interface ThemeStorage {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
}

export function isThemePreference(value: unknown): value is ThemePreference {
  return typeof value === "string" && (THEME_PREFERENCES as readonly string[]).includes(value);
}

/** Read the stored preference; missing, corrupt or unreadable storage yields `null`. */
export function readStoredTheme(storage: ThemeStorage | null | undefined): ThemePreference | null {
  if (!storage) return null;
  try {
    const raw = storage.getItem(THEME_STORAGE_KEY);
    return isThemePreference(raw) ? raw : null;
  } catch {
    return null;
  }
}

export function writeStoredTheme(
  storage: ThemeStorage | null | undefined,
  preference: ThemePreference,
): void {
  if (!storage) return;
  try {
    storage.setItem(THEME_STORAGE_KEY, preference);
  } catch {
    // Quota exceeded / storage disabled: the in-memory choice still applies.
  }
}

/** The stored valid choice wins; otherwise follow the operating system. */
export function resolveInitialThemePreference(
  storage: ThemeStorage | null | undefined,
): ThemePreference {
  return readStoredTheme(storage) ?? DEFAULT_THEME_PREFERENCE;
}

/** Resolve `system` from the media query answer; absent support falls back to dark. */
export function resolveTheme(
  preference: ThemePreference,
  options: { systemPrefersLight?: boolean | null } = {},
): ResolvedTheme {
  if (preference === "light" || preference === "dark") return preference;
  return options.systemPrefersLight === true ? "light" : "dark";
}

function storage(): ThemeStorage | null {
  try {
    return (globalThis as { localStorage?: ThemeStorage }).localStorage ?? null;
  } catch {
    return null;
  }
}

/** `prefers-color-scheme: light`; `null` when the environment cannot tell. */
export function systemPrefersLight(): boolean | null {
  try {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") return null;
    return window.matchMedia("(prefers-color-scheme: light)").matches;
  } catch {
    return null;
  }
}

/** Keep `<html data-theme>` in sync; CSS tokens and `color-scheme` follow it. */
export function applyDocumentTheme(theme: ResolvedTheme): void {
  if (typeof document === "undefined") return;
  document.documentElement.dataset.theme = theme;
}

const preference = ref<ThemePreference>(DEFAULT_THEME_PREFERENCE);
const resolved = ref<ResolvedTheme>("dark");
let listening = false;

function syncTheme(): void {
  resolved.value = resolveTheme(preference.value, { systemPrefersLight: systemPrefersLight() });
  applyDocumentTheme(resolved.value);
}

function listenForSystemTheme(): void {
  if (listening || typeof window === "undefined" || typeof window.matchMedia !== "function") return;
  try {
    const query = window.matchMedia("(prefers-color-scheme: light)");
    if (typeof query.addEventListener !== "function") return;
    query.addEventListener("change", () => {
      if (preference.value === "system") syncTheme();
    });
    listening = true;
  } catch {
    // No live media query support: the initial resolution still applies.
  }
}

/** Applies the stored preference at startup and follows OS changes in `system` mode. */
export function initTheme(): void {
  preference.value = resolveInitialThemePreference(storage());
  syncTheme();
  listenForSystemTheme();
}

export function setThemePreference(
  next: ThemePreference,
  options: { persist?: boolean } = {},
): void {
  if (!isThemePreference(next)) return;
  preference.value = next;
  syncTheme();
  if (options.persist !== false) writeStoredTheme(storage(), next);
}

/** Shared read-only state and the setter used by the settings screen. */
export function useTheme() {
  return {
    preference: readonly(preference),
    resolved: readonly(resolved),
    setPreference: setThemePreference,
  };
}
