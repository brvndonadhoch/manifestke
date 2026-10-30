import { useEffect, useState } from "react";

export type SidebarTheme = "dark" | "light";
const KEY = "manifestke.sidebar";

export function getSidebarTheme(): SidebarTheme {
  try {
    return localStorage.getItem(KEY) === "light" ? "light" : "dark";
  } catch {
    return "dark";
  }
}

export function useSidebarTheme(): [SidebarTheme, (t: SidebarTheme) => void] {
  const [theme, setTheme] = useState<SidebarTheme>(getSidebarTheme);
  useEffect(() => {
    document.documentElement.dataset.sidebar = theme;
  }, [theme]);
  return [
    theme,
    (t) => {
      setTheme(t);
      try {
        localStorage.setItem(KEY, t);
      } catch {
        /* private mode: the choice lasts for this visit */
      }
    },
  ];
}
