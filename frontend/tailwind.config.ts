import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}", "./lib/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        onyx: "#0E0E11",
        panel: "#16161b",
        card: "#1c1c23",
        ivory: "#F7F5F0",
        champagne: "#C8A96A",
        muted: "#9aa0ad",
      },
      fontFamily: {
        display: ["Georgia", "Cambria", "Times New Roman", "serif"],
        sans: ["system-ui", "-apple-system", "Segoe UI", "Roboto", "sans-serif"],
      },
      boxShadow: {
        soft: "0 8px 30px rgba(0,0,0,0.28)",
      },
    },
  },
  plugins: [],
};

export default config;
