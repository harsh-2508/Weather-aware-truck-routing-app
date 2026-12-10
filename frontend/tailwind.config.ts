import type { Config } from "tailwindcss";

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        risk: {
          low: "#15803d",
          moderate: "#ca8a04",
          high: "#ea580c",
          severe: "#dc2626",
          noTravel: "#7f1d1d",
        },
      },
    },
  },
  plugins: [],
} satisfies Config;
