import { useCallback, useEffect, useState } from "react";

export type Theme = "light" | "dark" | "system";
const KEY = "merqli.theme";

function read(): Theme {
  try {
    const v = localStorage.getItem(KEY);
    if (v === "light" || v === "dark") return v;
  } catch {
    /* storage unavailable: fall through to system */
  }
  return "system";
}

function apply(theme: Theme) {
  if (theme === "system") delete document.documentElement.dataset.theme;
  else document.documentElement.dataset.theme = theme;
}

export function useTheme(): [Theme, (t: Theme) => void] {
  // "system" on the server and on the first client render keeps the prerendered HTML and the
  // hydrated page identical. The inline script in index.html has already applied the saved theme.
  const [theme, setThemeState] = useState<Theme>("system");

  useEffect(() => setThemeState(read()), []);

  const setTheme = useCallback((t: Theme) => {
    try {
      if (t === "system") localStorage.removeItem(KEY);
      else localStorage.setItem(KEY, t);
    } catch {
      /* ignore */
    }
    apply(t);
    setThemeState(t);
  }, []);

  return [theme, setTheme];
}
