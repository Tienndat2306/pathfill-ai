/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        display: ['"Fraunces"', "Georgia", "serif"],
        sans: ['"Plus Jakarta Sans"', "system-ui", "sans-serif"],
        mono: ['"JetBrains Mono"', "ui-monospace", "monospace"],
      },
      colors: {
        background: "hsl(var(--background))",
        foreground: "hsl(var(--foreground))",
        card: "hsl(var(--card))",
        "card-foreground": "hsl(var(--card-foreground))",
        primary: {
          DEFAULT: "hsl(var(--primary))",
          foreground: "hsl(var(--primary-foreground))",
        },
        accent: {
          DEFAULT: "hsl(var(--accent))",
          foreground: "hsl(var(--accent-foreground))",
        },
        secondary: {
          DEFAULT: "hsl(var(--secondary))",
          foreground: "hsl(var(--secondary-foreground))",
        },
        muted: {
          DEFAULT: "hsl(var(--muted))",
          foreground: "hsl(var(--muted-foreground))",
        },
        border: "hsl(var(--border))",
        cream: {
          50: "#FDFBF7",
          100: "#F7F1E8",
          200: "#ECE1D2",
        },
        warm: {
          50: "#FAF8F6",
          100: "#F3EFEA",
          200: "#E5DFD7",
          300: "#CFC6BC",
          400: "#A89E93",
          500: "#82776C",
          600: "#635950",
          700: "#473F38",
          800: "#2E2823",
          900: "#1D1916",
        },
        coral: {
          50: "#FFF4F1",
          100: "#FFE5DE",
          200: "#FFC9BA",
          500: "#F25C3B",
          600: "#E84A28",
          700: "#C73719",
        },
      },
      keyframes: {
        slideUp: {
          "0%": { opacity: "0", transform: "translateY(14px)" },
          "100%": { opacity: "1", transform: "translateY(0)" },
        },
        shimmerSweep: {
          "0%": { opacity: "0", transform: "rotate(45deg) translate(-120%)" },
          "15%": { opacity: "1" },
          "85%": { opacity: "1" },
          "100%": { opacity: "0", transform: "rotate(45deg) translate(240%)" },
        },
        hintPulse: {
          "0%, 100%": { boxShadow: "inset 0 0 0 3px hsl(var(--hint))", transform: "scale(1)" },
          "50%": { boxShadow: "inset 0 0 0 4px hsl(var(--hint))", transform: "scale(0.95)" },
        },
      },
      animation: {
        "slide-up": "slideUp 0.35s ease-out both",
        "shimmer-sweep": "shimmerSweep 1.15s ease-in-out forwards",
        "hint-pulse": "hintPulse 1.1s ease-in-out infinite",
      },
    },
  },
  plugins: [],
};
