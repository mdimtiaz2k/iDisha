import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{ts,tsx}", "../../packages/ui/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        primary: "#D97757",
        "primary-dark": "#A14A2E",
        "bg-warm": "#f6f1e8",
        "text-primary": "#29261b",
        surface: "#ffffff",
      },
    },
  },
  plugins: [],
};

export default config;
