const c = (name) => `hsl(var(--${name}) / <alpha-value>)`;

/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./public.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        border: c("border"),
        input: c("input"),
        ring: c("ring"),
        background: c("background"),
        foreground: c("foreground"),
        success: c("success"),
        warning: c("warning"),
        navy: c("navy"),
        accent: c("accent"),
        primary: { DEFAULT: c("primary"), foreground: c("primary-foreground") },
        muted: { DEFAULT: c("muted"), foreground: c("muted-foreground") },
        destructive: { DEFAULT: c("destructive") },
        sidebar: {
          DEFAULT: c("sidebar-bg"),
          fg: c("sidebar-fg"),
          muted: c("sidebar-muted"),
          hover: c("sidebar-hover"),
          border: c("sidebar-border"),
        },
      },
      boxShadow: {
        card: "0 1px 2px rgb(16 24 40 / 0.04), 0 1px 3px rgb(16 24 40 / 0.06)",
      },
    },
  },
  plugins: [],
};
