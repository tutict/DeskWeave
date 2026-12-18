import { describe, expect, it } from "vitest";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const srcRoot = resolve(here, "..");
const tokensCss = readFileSync(resolve(here, "tokens.css"), "utf8");
const styleCss = readFileSync(resolve(srcRoot, "style.css"), "utf8");

function block(source: string, selector: string): string {
  const stripped = source.replace(/\/\*[\s\S]*?\*\//g, "");
  const escaped = selector.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const match = stripped.match(new RegExp(`${escaped}\\s*\\{([\\s\\S]*?)\\}`));
  return match?.[1] ?? "";
}

function declarations(source: string): Record<string, string> {
  const entries: Record<string, string> = {};
  for (const match of source.matchAll(/(--[\w-]+)\s*:\s*([^;]+);/g)) {
    entries[match[1]!] = match[2]!.replace(/\s+/g, " ").trim();
  }
  return entries;
}

const darkSource = block(tokensCss, ':root,\n:root[data-theme="dark"]');
const lightSource = block(tokensCss, ':root[data-theme="light"]');
const dark = declarations(darkSource);
const light = { ...dark, ...declarations(lightSource) };

type Rgb = [number, number, number];

function hex(value: string): Rgb {
  const match = /^#([0-9a-fA-F]{6})$/.exec(value.trim());
  if (!match) throw new Error(`Expected a 6-digit hex colour, got ${value}`);
  const raw = match[1]!;
  return [
    parseInt(raw.slice(0, 2), 16),
    parseInt(raw.slice(2, 4), 16),
    parseInt(raw.slice(4, 6), 16),
  ];
}

function token(theme: Record<string, string>, name: string, depth = 0): Rgb {
  const value = theme[name];
  if (!value) throw new Error(`Missing token ${name}`);
  const reference = /^var\((--[\w-]+)\)$/.exec(value.trim());
  if (reference) {
    if (depth > 5) throw new Error(`Circular token reference at ${name}`);
    return token(theme, reference[1]!, depth + 1);
  }
  return hex(value);
}

function channel(value: number): number {
  const srgb = value / 255;
  return srgb <= 0.03928 ? srgb / 12.92 : ((srgb + 0.055) / 1.055) ** 2.4;
}

function luminance([r, g, b]: Rgb): number {
  return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b);
}

function contrast(a: Rgb, b: Rgb): number {
  const la = luminance(a);
  const lb = luminance(b);
  return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05);
}

function mix(fg: Rgb, bg: Rgb, alpha: number): Rgb {
  return [0, 1, 2].map((i) => fg[i]! * alpha + bg[i]! * (1 - alpha)) as Rgb;
}

function softAlpha(raw: string | undefined): number {
  const match = raw ? /(\d+)%/.exec(raw) : null;
  if (!match) throw new Error(`Expected a percentage in ${raw}`);
  return Number(match[1]) / 100;
}

const themes = [
  ["dark", dark],
  ["light", light],
] as const;

describe("design tokens", () => {
  it("declares the dark baseline and a light override block", () => {
    expect(dark["--dw-bg"]).toBeTruthy();
    expect(lightSource.trim().length).toBeGreaterThan(100);
    expect(dark["--dw-text"]).toBeTruthy();
    expect(light["--dw-text"]).toBeTruthy();
  });

  it.each(themes)("%s exposes every required semantic token", (_name, theme) => {
    for (const key of [
      "--dw-bg",
      "--dw-surface",
      "--dw-surface-raised",
      "--dw-surface-hover",
      "--dw-border",
      "--dw-border-strong",
      "--dw-control-border",
      "--dw-control-border-hover",
      "--dw-text",
      "--dw-text-secondary",
      "--dw-muted",
      "--dw-accent",
      "--dw-accent-hover",
      "--dw-accent-active",
      "--dw-accent-text",
      "--dw-accent-soft",
      "--dw-on-accent",
      "--dw-ok",
      "--dw-warn",
      "--dw-danger",
      "--dw-info",
      "--dw-ok-soft",
      "--dw-warn-soft",
      "--dw-danger-soft",
      "--dw-info-soft",
      "--dw-disabled-bg",
      "--dw-disabled-text",
      "--dw-focus-halo",
      "--dw-focus-ring-color",
      "--dw-focus-ring",
      "--dw-duration-fast",
      "--dw-duration-base",
      "--dw-ease",
      "--dw-font-sans",
      "--dw-font-mono",
    ]) {
      expect(theme[key], `${_name} ${key}`).toBeTruthy();
    }
  });

  it.each(themes)("%s keeps every text role at AA (>= 4.5:1)", (name, theme) => {
    const surface = token(theme, "--dw-surface");
    const bg = token(theme, "--dw-bg");
    const hover = token(theme, "--dw-surface-hover");
    const accent = token(theme, "--dw-accent");
    const accentHover = token(theme, "--dw-accent-hover");
    const accentText = token(theme, "--dw-accent-text");
    const onAccent = token(theme, "--dw-on-accent");

    const checks: [string, Rgb, Rgb][] = [
      ["text on surface", token(theme, "--dw-text"), surface],
      ["text on bg", token(theme, "--dw-text"), bg],
      ["text-secondary on surface", token(theme, "--dw-text-secondary"), surface],
      ["text-secondary on hover", token(theme, "--dw-text-secondary"), hover],
      ["muted on surface", token(theme, "--dw-muted"), surface],
      ["muted on bg", token(theme, "--dw-muted"), bg],
      ["accent-text on surface", accentText, surface],
      ["accent-text on bg", accentText, bg],
      ["on-accent on accent", onAccent, accent],
      ["on-accent on accent-hover", onAccent, accentHover],
      [
        "disabled-text on disabled-bg",
        token(theme, "--dw-disabled-text"),
        token(theme, "--dw-disabled-bg"),
      ],
      [
        "accent-text on accent-soft",
        accentText,
        mix(accent, surface, softAlpha(theme["--dw-accent-soft"])),
      ],
    ];
    for (const semantic of ["ok", "warn", "danger", "info"] as const) {
      const color = token(theme, `--dw-${semantic}`);
      const soft = mix(color, surface, softAlpha(theme[`--dw-${semantic}-soft`]));
      checks.push([`${semantic} on surface`, color, surface]);
      checks.push([`${semantic} on ${semantic}-soft`, color, soft]);
    }

    for (const [label, fg, bgColor] of checks) {
      expect(contrast(fg, bgColor), `${name}: ${label}`).toBeGreaterThanOrEqual(4.5);
    }
  });

  it.each(themes)("%s keeps focus rings and control borders at >= 3:1", (name, theme) => {
    const surface = token(theme, "--dw-surface");
    const halo = token(theme, "--dw-focus-halo");
    expect(
      contrast(token(theme, "--dw-focus-ring-color"), halo),
      `${name} focus ring`,
    ).toBeGreaterThanOrEqual(3);
    expect(
      contrast(token(theme, "--dw-control-border"), surface),
      `${name} control border`,
    ).toBeGreaterThanOrEqual(3);
    expect(
      contrast(token(theme, "--dw-control-border-hover"), surface),
      `${name} control border hover`,
    ).toBeGreaterThanOrEqual(3);
  });

  it("applies the focus ring and reduced-motion guard globally", () => {
    expect(styleCss).toContain(":focus-visible");
    expect(styleCss).toContain("var(--dw-focus-ring)");
    expect(styleCss).toContain("prefers-reduced-motion: reduce");
  });

  it("keeps raw colour literals inside tokens.css and a single shared spinner keyframe", () => {
    const files: string[] = [];
    const walk = (dir: string): void => {
      for (const entry of readdirSync(dir)) {
        const full = join(dir, entry);
        if (statSync(full).isDirectory()) walk(full);
        else if (full.endsWith(".vue")) files.push(full);
      }
    };
    walk(join(srcRoot, "components"));
    walk(join(srcRoot, "views"));
    files.push(join(srcRoot, "App.vue"));

    const rawColours: string[] = [];
    let spinnerKeyframes = 0;
    for (const file of files) {
      const source = readFileSync(file, "utf8");
      for (const match of source.matchAll(/#[0-9a-fA-F]{3,8}\b|rgba?\(/g)) {
        rawColours.push(`${file}: ${match[0]}`);
      }
      spinnerKeyframes += [...source.matchAll(/@keyframes\s+spin\s*\{/g)].length;
    }
    expect(rawColours).toEqual([]);
    expect(spinnerKeyframes).toBe(1);
  });
});
