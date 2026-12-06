/** Tokens da identidade visual WTX: preto/grafite, azul elétrico, branco e cinza. */
/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        wtx: {
          bg: "#0A0D12",
          surface: "#12161D",
          raised: "#1A1F28",
          border: "#232A35",
          blue: "#2563EB",
          "blue-hover": "#3B82F6",
          text: "#FFFFFF",
          muted: "#9AA3B2",
          danger: "#EF4444",
          success: "#22C55E",
        },
      },
      fontFamily: {
        sans: ["Inter", "ui-sans-serif", "system-ui", "-apple-system", "Segoe UI", "Roboto", "sans-serif"],
      },
      keyframes: {
        "fade-in": { from: { opacity: "0", transform: "translateY(4px)" }, to: { opacity: "1", transform: "none" } },
      },
      animation: { "fade-in": "fade-in 180ms ease-out" },
    },
  },
  plugins: [],
};
