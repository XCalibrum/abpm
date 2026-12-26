// SPDX-License-Identifier: LicenseRef-ABPM
import type { Config } from "tailwindcss";

// Kolory jako zmienne CSS (src/index.css) — kontrast sprawdzony pod WCAG AA.
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  darkMode: "class",
  theme: {
    extend: {
      colors: {
        bg: "rgb(var(--bg) / <alpha-value>)",
        surface: "rgb(var(--surface) / <alpha-value>)",
        raised: "rgb(var(--raised) / <alpha-value>)",
        border: "rgb(var(--border) / <alpha-value>)",
        field: "rgb(var(--field) / <alpha-value>)",
        text: "rgb(var(--text) / <alpha-value>)",
        muted: "rgb(var(--muted) / <alpha-value>)",
        accent: "rgb(var(--accent) / <alpha-value>)",
        danger: "rgb(var(--danger) / <alpha-value>)",
        success: "rgb(var(--success) / <alpha-value>)",
        warning: "rgb(var(--warning) / <alpha-value>)",
        reject: "rgb(var(--reject) / <alpha-value>)",
        advanced: "rgb(var(--advanced) / <alpha-value>)",
        kind: {
          agent: "rgb(var(--kind-agent) / <alpha-value>)",
          form: "rgb(var(--kind-form) / <alpha-value>)",
          object: "rgb(var(--kind-object) / <alpha-value>)",
          publish: "rgb(var(--kind-publish) / <alpha-value>)",
          sub: "rgb(var(--kind-sub) / <alpha-value>)",
          event: "rgb(var(--kind-event) / <alpha-value>)",
          gate: "rgb(var(--kind-gate) / <alpha-value>)",
          wait: "rgb(var(--kind-wait) / <alpha-value>)",
          end: "rgb(var(--kind-end) / <alpha-value>)",
        },
      },
      fontFamily: {
        sans: ["Inter", "Segoe UI", "system-ui", "sans-serif"],
        mono: ["JetBrains Mono", "Cascadia Code", "Consolas", "monospace"],
      },
      boxShadow: {
        glow: "0 0 0 1px rgb(var(--accent) / 0.35), 0 0 18px rgb(var(--accent) / 0.18)",
      },
      keyframes: {
        "hourglass": { "0%, 80%": { transform: "rotate(0deg)" }, "100%": { transform: "rotate(180deg)" } },
        "fade-in": { from: { opacity: "0", transform: "translateY(4px)" }, to: { opacity: "1" } },
        "pick-flash": { "0%, 60%": { boxShadow: "0 0 0 3px rgb(var(--accent) / 0.55)" }, "100%": { boxShadow: "0 0 0 0 rgb(var(--accent) / 0)" } },
      },
      animation: {
        "pick-flash": "pick-flash 1.6s ease-out 2",
        hourglass: "hourglass 1.6s ease-in-out infinite",
        "fade-in": "fade-in 160ms ease-out",
      },
    },
  },
  plugins: [],
} satisfies Config;
