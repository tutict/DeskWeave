import { readdirSync, readFileSync, statSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

import enUS from "./locales/en-US";
import zhCN from "./locales/zh-CN";

const here = dirname(fileURLToPath(import.meta.url));
const srcRoot = resolve(here, "..");
const desktopRoot = resolve(srcRoot, "..");

function walk(directory: string): string[] {
  const files: string[] = [];
  for (const entry of readdirSync(directory)) {
    const full = join(directory, entry);
    if (statSync(full).isDirectory()) files.push(...walk(full));
    else files.push(full);
  }
  return files;
}

const vueFiles = walk(srcRoot).filter((file) => file.endsWith(".vue"));
const sourceFiles = walk(srcRoot).filter(
  (file) => (file.endsWith(".vue") || file.endsWith(".ts")) && !file.endsWith(".test.ts"),
);

/** Attributes whose value is read or announced to the user. */
const TRANSLATABLE_ATTRIBUTES = [
  "title",
  "aria-label",
  "aria-description",
  "aria-valuetext",
  "aria-roledescription",
  "placeholder",
  "alt",
];

function templateOf(source: string): string {
  const match = /<template>([\s\S]*)<\/template>/.exec(source);
  return match?.[1] ?? "";
}

/** Text nodes outside tags and mustache interpolations, ignoring attribute contents. */
function literalTextNodes(template: string): string[] {
  const nodes: string[] = [];
  let text = "";
  let index = 0;

  const flush = (): void => {
    const value = text.replace(/\s+/g, " ").trim();
    if (value) nodes.push(value);
    text = "";
  };

  while (index < template.length) {
    const char = template[index]!;
    if (char === "<") {
      flush();
      if (template.startsWith("<!--", index)) {
        const end = template.indexOf("-->", index + 4);
        index = end === -1 ? template.length : end + 3;
        continue;
      }
      let quote: string | null = null;
      index += 1;
      while (index < template.length) {
        const current = template[index]!;
        if (quote) {
          if (current === quote) quote = null;
        } else if (current === '"' || current === "'") {
          quote = current;
        } else if (current === ">") {
          index += 1;
          break;
        }
        index += 1;
      }
      continue;
    }
    if (template.startsWith("{{", index)) {
      const end = template.indexOf("}}", index + 2);
      index = end === -1 ? template.length : end + 2;
      continue;
    }
    text += char;
    index += 1;
  }
  flush();
  return nodes.filter((node) => /[A-Za-z]{2,}|[\u4e00-\u9fff]/.test(node));
}

function lookupMessage(catalog: unknown, key: string): unknown {
  return key.split(".").reduce<unknown>((node, part) => {
    return node && typeof node === "object" ? (node as Record<string, unknown>)[part] : undefined;
  }, catalog);
}

describe("hardcoded user-visible copy", () => {
  it("has templates and source files to scan (guards against an empty read)", () => {
    expect(vueFiles.length).toBeGreaterThanOrEqual(10);
    expect(sourceFiles.length).toBeGreaterThanOrEqual(20);
  });

  it("leaves no literal text in Vue templates — every visible word comes from a message key", () => {
    const found: string[] = [];

    for (const file of vueFiles) {
      const template = templateOf(readFileSync(file, "utf8"));
      expect(template.length, file).toBeGreaterThan(20);

      for (const text of literalTextNodes(template)) found.push(`${file}: ${text}`);
    }

    expect(found).toEqual([]);
  });

  it("binds every user-facing attribute to data instead of a static string", () => {
    const pattern = new RegExp(
      `(?<![:\\w@.-])(${TRANSLATABLE_ATTRIBUTES.join("|")})\\s*=\\s*"([^"]*)"`,
      "g",
    );
    const found: string[] = [];

    for (const file of vueFiles) {
      const template = templateOf(readFileSync(file, "utf8")).replace(/<!--[\s\S]*?-->/g, "");
      for (const match of template.matchAll(pattern)) {
        if ((match[2] ?? "").trim().length > 0) found.push(`${file}: ${match[1]}="${match[2]}"`);
      }
    }

    expect(found).toEqual([]);
  });

  it("uses only keys that exist in both catalogs for literal t() and translateMessage() calls", () => {
    const keyPattern = /\b(?:t|translateMessage)\(\s*["']([^"']+)["']/g;
    const keys = new Set<string>();

    for (const file of sourceFiles) {
      const source = readFileSync(file, "utf8");
      for (const match of source.matchAll(keyPattern)) keys.add(match[1]!);
    }

    expect(keys.size).toBeGreaterThan(100);
    for (const key of keys) {
      for (const [name, catalog] of [
        ["en-US", enUS],
        ["zh-CN", zhCN],
      ] as const) {
        const value = lookupMessage(catalog, key);
        expect(typeof value === "string" && value.trim().length > 0, `${name} ${key}`).toBe(true);
      }
    }
  });

  it("keeps the static HTML title equal to the non-translated product name", () => {
    const html = readFileSync(resolve(desktopRoot, "index.html"), "utf8");
    const title = /<title>([^<]+)<\/title>/.exec(html)?.[1]?.trim();
    expect(title).toBe("DeskWeave");
    expect(enUS.app.name).toBe(title);
    expect(zhCN.app.name).toBe(title);
  });
});
