import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        brand: {
          50: "#FFF3ED",
          100: "#FFE3D4",
          400: "#FF7A3D",
          500: "#FF5A1F",
          600: "#E6430D",
        },
        navy: {
          950: "#070B14",
          900: "#0B1120",
          800: "#111A2E",
          700: "#1B2844",
          600: "#273759",
        },
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "-apple-system", "sans-serif"],
      },
    },
  },
  plugins: [],
};

export default config;
