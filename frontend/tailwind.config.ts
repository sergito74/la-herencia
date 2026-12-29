import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/lib/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        // Paleta B "Grafito + verde campo" (29/12/2026): neutros zinc, acción grafito, verde solo en lo activo.
        background: "#FAFAFA",
        surface: { DEFAULT: "#FFFFFF", sunken: "#F4F4F5" },
        border: { DEFAULT: "#E4E4E7", strong: "#D4D4D8" },
        ink: { primary: "#18181B", secondary: "#52525B", muted: "#A1A1AA" },
        accion: { DEFAULT: "#18181B", hover: "#27272A" },
        nav: { DEFAULT: "#18181B", item: "#A1A1AA", activo: "#27272A", borde: "#3F3F46" },
        agro: { DEFAULT: "#15803D", light: "#DCFCE7" },
        livestock: { DEFAULT: "#B45309", light: "#FEF3C7" },
        finance: { DEFAULT: "#2563EB", light: "#DBEAFE" },
        status: {
          success: "#15803D",
          "success-bg": "#DCFCE7",
          warning: "#B45309",
          "warning-bg": "#FEF3C7",
          danger: "#DC2626",
          "danger-bg": "#FEE2E2",
          neutral: "#52525B",
          "neutral-bg": "#F4F4F5",
        },
      },
      fontFamily: { sans: ["var(--font-inter)", "system-ui", "sans-serif"] },
      borderRadius: { sm: "4px", md: "6px", lg: "8px", xl: "10px" },
    },
  },
  plugins: [],
};

export default config;
