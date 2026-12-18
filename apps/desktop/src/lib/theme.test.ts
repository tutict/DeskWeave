import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  applyDocumentTheme,
  DEFAULT_THEME_PREFERENCE,
  initTheme,
  isThemePreference,
  readStoredTheme,
  resolveInitialThemePreference,
  resolveTheme,
  setThemePreference,
  systemPrefersLight,
  THEME_PREFERENCES,
  THEME_STORAGE_KEY,
  useTheme,
  writeStoredTheme,
  type ThemeStorage,
} from "./theme";

type MediaListener = (event: MediaQueryListEvent) => void;

let systemLight = false;
let mediaListener: MediaListener | null = null;
const matchMediaStub = vi.fn((query: string) => ({
  matches: systemLight,
  media: query,
  onchange: null,
  addEventListener: (type: string, listener: MediaListener) => {
    if (type === "change") mediaListener = listener;
  },
  removeEventListener: vi.fn(),
  addListener: vi.fn(),
  removeListener: vi.fn(),
  dispatchEvent: vi.fn(() => false),
}));

Object.defineProperty(window, "matchMedia", {
  configurable: true,
  writable: true,
  value: matchMediaStub,
});

function fakeStorage(initial: Record<string, string> = {}): ThemeStorage & {
  data: Record<string, string>;
} {
  const data = { ...initial };
  return {
    data,
    getItem(key: string) {
      return Object.hasOwn(data, key) ? data[key]! : null;
    },
    setItem(key: string, value: string) {
      data[key] = value;
    },
  };
}

beforeEach(() => {
  systemLight = false;
  setThemePreference("system", { persist: false });
  localStorage.clear();
});

describe("theme preference model", () => {
  it("knows the three supported preferences and rejects anything else", () => {
    expect(THEME_PREFERENCES).toEqual(["system", "light", "dark"]);
    expect(DEFAULT_THEME_PREFERENCE).toBe("system");
    expect(isThemePreference("system")).toBe(true);
    expect(isThemePreference("light")).toBe(true);
    expect(isThemePreference("dark")).toBe(true);
    expect(isThemePreference("LIGHT")).toBe(false);
    expect(isThemePreference("")).toBe(false);
    expect(isThemePreference(null)).toBe(false);
    expect(isThemePreference(1)).toBe(false);
  });

  it("reads only valid stored values and tolerates corrupt or failing storage", () => {
    expect(readStoredTheme(null)).toBeNull();
    expect(readStoredTheme(fakeStorage())).toBeNull();
    expect(readStoredTheme(fakeStorage({ [THEME_STORAGE_KEY]: "light" }))).toBe("light");
    expect(readStoredTheme(fakeStorage({ [THEME_STORAGE_KEY]: "klingon" }))).toBeNull();
    const broken: ThemeStorage = {
      getItem: () => {
        throw new Error("storage disabled");
      },
      setItem: vi.fn(),
    };
    expect(readStoredTheme(broken)).toBeNull();
    expect(resolveInitialThemePreference(broken)).toBe("system");
  });

  it("stores the preference under the shared key and ignores write failures", () => {
    const storage = fakeStorage();
    writeStoredTheme(storage, "dark");
    expect(storage.data[THEME_STORAGE_KEY]).toBe("dark");
    const broken: ThemeStorage = {
      getItem: () => null,
      setItem: () => {
        throw new Error("quota exceeded");
      },
    };
    expect(() => writeStoredTheme(broken, "light")).not.toThrow();
    expect(() => writeStoredTheme(null, "light")).not.toThrow();
  });

  it("lets a stored explicit preference win over the system", () => {
    expect(resolveInitialThemePreference(fakeStorage({ [THEME_STORAGE_KEY]: "dark" }))).toBe(
      "dark",
    );
    expect(resolveInitialThemePreference(fakeStorage({ [THEME_STORAGE_KEY]: "light" }))).toBe(
      "light",
    );
    expect(resolveInitialThemePreference(fakeStorage())).toBe("system");
    expect(resolveInitialThemePreference(fakeStorage({ [THEME_STORAGE_KEY]: "nope" }))).toBe(
      "system",
    );
  });

  it("resolves system from the media answer and explicit values regardless of it", () => {
    expect(resolveTheme("system", { systemPrefersLight: true })).toBe("light");
    expect(resolveTheme("system", { systemPrefersLight: false })).toBe("dark");
    expect(resolveTheme("system", { systemPrefersLight: null })).toBe("dark");
    expect(resolveTheme("system")).toBe("dark");
    expect(resolveTheme("light", { systemPrefersLight: false })).toBe("light");
    expect(resolveTheme("dark", { systemPrefersLight: true })).toBe("dark");
  });

  it("writes the resolved theme onto the document element", () => {
    applyDocumentTheme("light");
    expect(document.documentElement.dataset.theme).toBe("light");
    applyDocumentTheme("dark");
    expect(document.documentElement.dataset.theme).toBe("dark");
  });
});

describe("theme runtime", () => {
  it("applies a stored explicit preference on startup", () => {
    localStorage.setItem(THEME_STORAGE_KEY, "light");
    systemLight = false;
    initTheme();
    const { preference, resolved } = useTheme();
    expect(preference.value).toBe("light");
    expect(resolved.value).toBe("light");
    expect(document.documentElement.dataset.theme).toBe("light");
  });

  it("switches immediately, persists the choice and still applies when storage throws", () => {
    const { preference, resolved } = useTheme();
    setThemePreference("light");
    expect(preference.value).toBe("light");
    expect(resolved.value).toBe("light");
    expect(document.documentElement.dataset.theme).toBe("light");
    expect(localStorage.getItem(THEME_STORAGE_KEY)).toBe("light");

    setThemePreference("dark");
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(localStorage.getItem(THEME_STORAGE_KEY)).toBe("dark");

    const setItem = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("quota exceeded");
    });
    try {
      setThemePreference("light");
      expect(preference.value).toBe("light");
      expect(document.documentElement.dataset.theme).toBe("light");
    } finally {
      setItem.mockRestore();
    }
  });

  it("ignores values outside the supported preferences", () => {
    setThemePreference("light");
    setThemePreference("sepia" as never);
    expect(useTheme().preference.value).toBe("light");
    expect(document.documentElement.dataset.theme).toBe("light");
  });

  it("follows system changes only while following the system", () => {
    initTheme();
    const { resolved } = useTheme();
    expect(mediaListener).not.toBeNull();
    expect(resolved.value).toBe("dark");
    expect(document.documentElement.dataset.theme).toBe("dark");

    systemLight = true;
    mediaListener!({
      matches: true,
      media: "(prefers-color-scheme: light)",
    } as MediaQueryListEvent);
    expect(resolved.value).toBe("light");
    expect(document.documentElement.dataset.theme).toBe("light");
    expect(systemPrefersLight()).toBe(true);

    setThemePreference("dark");
    systemLight = false;
    mediaListener!({
      matches: false,
      media: "(prefers-color-scheme: light)",
    } as MediaQueryListEvent);
    expect(resolved.value).toBe("dark");
    expect(document.documentElement.dataset.theme).toBe("dark");
  });

  it("reports an unknown system preference when matchMedia is unavailable", () => {
    const original = window.matchMedia;
    Object.defineProperty(window, "matchMedia", {
      configurable: true,
      writable: true,
      value: undefined,
    });
    try {
      expect(systemPrefersLight()).toBeNull();
    } finally {
      Object.defineProperty(window, "matchMedia", {
        configurable: true,
        writable: true,
        value: original,
      });
    }
  });
});
