import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        bg: "#090c12",
        surface: "#0f141d",
        border: "#232d3f",
      },
    },
  },
  plugins: [],
};

export default config;
