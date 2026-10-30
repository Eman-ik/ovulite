import React, { useEffect, useState } from "react";
import { ThemeContext, type Theme } from "./theme";

export function ThemeProvider({ children }: { children: React.ReactNode }) {
  const [theme, setTheme] = useState<Theme>(() => {
    const saved = localStorage.getItem("ovulite_theme");
    // Dark is the product default; a stored value still wins.
    return saved === "light" || saved === "dark" ? (saved as Theme) : "dark";
  });

  useEffect(() => {
    localStorage.setItem("ovulite_theme", theme);
    document.documentElement.setAttribute("data-theme", theme);
  }, [theme]);

  const toggleTheme = () => {
    setTheme((prev) => (prev === "light" ? "dark" : "light"));
  };

  return (
    <ThemeContext.Provider value={{ theme, toggleTheme }}>
      {children}
    </ThemeContext.Provider>
  );
}
