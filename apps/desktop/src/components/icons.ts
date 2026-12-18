/**
 * Inline SVG icon set — one consistent 24px outline grid, `currentColor` stroke.
 * Size is chosen by the consumer (16 or 20px), never by colour or theme.
 */
export type IconName =
  | "overview"
  | "tasks"
  | "references"
  | "plugins"
  | "logs"
  | "settings"
  | "refresh"
  | "external-link"
  | "copy"
  | "folder"
  | "search"
  | "alert-triangle"
  | "check-circle"
  | "check"
  | "info"
  | "monitor"
  | "sun"
  | "moon"
  | "chevron-down";

const ICON_NAMES: readonly IconName[] = [
  "overview",
  "tasks",
  "references",
  "plugins",
  "logs",
  "settings",
  "refresh",
  "external-link",
  "copy",
  "folder",
  "search",
  "alert-triangle",
  "check-circle",
  "check",
  "info",
  "monitor",
  "sun",
  "moon",
  "chevron-down",
];

/** Guard runtime values before they reach `<template v-if>` branches. */
export function isIconName(value: unknown): value is IconName {
  return typeof value === "string" && (ICON_NAMES as readonly string[]).includes(value);
}
