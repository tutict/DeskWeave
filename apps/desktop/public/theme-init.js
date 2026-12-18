/*
 * Applies the stored theme before the first paint.
 *
 * External same-origin classic script on purpose: the Tauri CSP does not allow
 * inline scripts, and this file runs before the stylesheet paints. Keep the
 * parsing rules in sync with src/lib/theme.ts.
 */
(function () {
  var STORAGE_KEY = "deskweave.theme";
  var stored = null;
  try {
    stored = window.localStorage.getItem(STORAGE_KEY);
  } catch {
    stored = null;
  }

  var preference;
  if (stored === "light" || stored === "dark" || stored === "system") {
    preference = stored;
  } else {
    preference = "system";
  }

  var resolved;
  if (preference === "light" || preference === "dark") {
    resolved = preference;
  } else {
    var prefersLight = false;
    try {
      prefersLight =
        typeof window.matchMedia === "function" &&
        window.matchMedia("(prefers-color-scheme: light)").matches;
    } catch {
      prefersLight = false;
    }
    resolved = prefersLight ? "light" : "dark";
  }

  document.documentElement.dataset.theme = resolved;
})();
