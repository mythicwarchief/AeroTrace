export type Theme = "light" | "dark";

export const THEME_STORAGE_KEY = "aerotrace.theme";

function readSystemTheme(): Theme {
  if (typeof window === "undefined" || !window.matchMedia) return "light";
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

function readStoredTheme(): Theme | null {
  if (typeof window === "undefined") return null;
  try {
    const value = window.localStorage.getItem(THEME_STORAGE_KEY);
    return value === "light" || value === "dark" ? value : null;
  } catch {
    return null;
  }
}

/** First-visit theme: persisted choice wins, otherwise the OS preference. */
export function resolveInitialTheme(): Theme {
  return readStoredTheme() ?? readSystemTheme();
}

/** Keep the document attributes in sync with React state and native form controls. */
export function applyThemeToDocument(theme: Theme) {
  if (typeof document === "undefined") return;
  const root = document.documentElement;
  root.dataset.theme = theme;
  root.classList.toggle("dark", theme === "dark");
  root.style.colorScheme = theme;
}

export function persistTheme(theme: Theme) {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(THEME_STORAGE_KEY, theme);
  } catch {
    // Storage can be unavailable (private mode/blocked cookies); the theme still applies.
  }
}

/** Read a live CSS custom property so canvas/SVG renderers follow the active theme. */
export function getThemeColor(name: string, fallback: string): string {
  if (typeof window === "undefined") return fallback;
  const token = name.startsWith("--") ? name : `--${name}`;
  const value = getComputedStyle(document.documentElement).getPropertyValue(token).trim();
  return value || fallback;
}
