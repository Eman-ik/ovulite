import React, { useEffect } from "react";
import { ThemeContext, type Theme } from "./theme";

// One theme for the whole app (owner, 4 December 2026, DEC-165): the product default. The switch was removed from
// Settings and the account menu, and a value a browser kept from it is no longer read.
const THEME: Theme = "dark";

export function ThemeProvider({ children }: { children: React.ReactNode }) {
  useEffect(() => {
    localStorage.removeItem("ovulite_theme");
    document.documentElement.setAttribute("data-theme", THEME);
  }, []);

  return (
    <ThemeContext.Provider value={{ theme: THEME }}>
      {children}
    </ThemeContext.Provider>
  );
}
