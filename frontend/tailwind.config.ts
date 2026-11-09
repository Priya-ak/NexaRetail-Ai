import type { Config } from "tailwindcss";
const config: Config = {
  darkMode: "class",
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: { extend: { colors: { brand: { 50: "#eef4ff", 100: "#dbe7ff", 500: "#3b6fe0", 600: "#2b59c3", 700: "#1f449a", 900: "#14294f" } } } },
  plugins: [],
};
export default config;
