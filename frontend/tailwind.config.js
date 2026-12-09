/**
 * Tokens da identidade WTX. Grafite com leve tom azulado, um único azul de destaque (o mesmo do widget do site)
 * e texto em névoa/cinza. Os nomes `wtx.*` são mantidos para que todas as telas herdem o tema.
 * @type {import('tailwindcss').Config}
 */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        wtx: {
          bg: "#0C0F14", // grafite base
          surface: "#131821", // painéis
          raised: "#1C232E", // elementos sobre painéis
          border: "#2A3340",
          blue: "#2F6BFF",
          "blue-hover": "#5588FF",
          "blue-text": "#7AA2FF", // azul legível sobre grafite (links, ícones ativos)
          text: "#E9EDF3",
          muted: "#8E99AB",
          danger: "#F0605D",
          success: "#34C77B",
          warn: "#F2B23E",
        },
      },
      fontFamily: {
        sans: ['"Onest Variable"', "ui-sans-serif", "system-ui", "-apple-system", "Segoe UI", "Roboto", "sans-serif"],
        mono: ["ui-monospace", "SFMono-Regular", "Menlo", "Consolas", "monospace"],
      },
      borderRadius: {
        // hierarquia: controles pequenos < painéis < superfícies flutuantes
        ctl: "8px",
        panel: "12px",
        float: "16px",
      },
      keyframes: {
        "fade-in": { from: { opacity: "0", transform: "translateY(4px)" }, to: { opacity: "1", transform: "none" } },
        // pulso do nó de agente em execução
        "node-pulse": {
          "0%, 100%": { boxShadow: "0 0 0 0 rgba(47,107,255,0.55)" },
          "50%": { boxShadow: "0 0 0 6px rgba(47,107,255,0)" },
        },
        // um agente "acende" quando entra na execução (login: uma única vez)
        "node-on": { from: { opacity: "0.28" }, to: { opacity: "1" } },
        "wire-on": { from: { transform: "scaleX(0)" }, to: { transform: "scaleX(1)" } },
        // luz que percorre o fio entre agentes
        "trace-run": { from: { backgroundPosition: "200% 0" }, to: { backgroundPosition: "-100% 0" } },
      },
      animation: {
        "fade-in": "fade-in 160ms ease-out",
        "node-pulse": "node-pulse 1.6s ease-in-out infinite",
        "trace-run": "trace-run 1.8s linear infinite",
        "node-on": "node-on 500ms ease-out forwards",
        "wire-on": "wire-on 420ms ease-out forwards",
      },
    },
  },
  plugins: [],
};
