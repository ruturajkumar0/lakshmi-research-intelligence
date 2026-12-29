/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ['"Inter"', 'system-ui', '-apple-system', 'sans-serif'],
        serif: ['"Newsreader"', 'Georgia', 'serif'],
        mono: ['"JetBrains Mono"', 'monospace'],
      },
      colors: {
        lri: {
          50: "#eef6ff",
          100: "#d9eaff",
          500: "#1d63dc",
          600: "#154eb5",
          700: "#113d8f",
          900: "#0b2454",
        },
        teal: {
          500: "#0d9488",
          600: "#0f766e",
        },
      },
    },
  },
  plugins: [],
};
