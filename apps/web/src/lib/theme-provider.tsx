import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";

import { ThemeContext } from "./theme-context";
import {
  applyThemeToDocument,
  persistTheme,
  resolveInitialTheme,
  type Theme,
} from "./theme-tokens";

/** Applies the active theme to the document and shares it with canvas/map renderers. */
export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setThemeState] = useState<Theme>(resolveInitialTheme);

  useEffect(() => {
    // The pre-paint script in index.html normally already did this; keep it
    // in sync if the provider is mounted in a different document context.
    applyThemeToDocument(theme);
  }, [theme]);

  const setTheme = useCallback((next: Theme) => {
    applyThemeToDocument(next);
    persistTheme(next);
    setThemeState(next);
  }, []);

  const toggleTheme = useCallback(() => {
    setTheme(theme === "dark" ? "light" : "dark");
  }, [setTheme, theme]);

  const value = useMemo(
    () => ({ theme, setTheme, toggleTheme }),
    [theme, setTheme, toggleTheme],
  );

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}
