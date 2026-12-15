import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  server: { port: 5173 },
  build: {
    target: "es2020",
    rollupOptions: {
      output: {
        // Bibliotecas que quase nunca mudam ficam em arquivos próprios: o navegador as guarda em cache entre deploys
        // e só baixa o gráfico (recharts) e o markdown nas telas que os usam.
        manualChunks(id) {
          if (!id.includes("node_modules")) return undefined;
          if (/node_modules\/(react|react-dom|react-router|react-router-dom|scheduler)\//.test(id)) return "vendor-react";
          if (/node_modules\/(recharts|d3-[^/]+|victory-vendor|recharts-scale|decimal\.js-light|fast-equals|lodash)\//.test(id)) return "vendor-charts";
          if (/node_modules\/(react-markdown|remark-[^/]+|rehype-[^/]+|micromark[^/]*|mdast-[^/]+|hast-[^/]+|unified|unist-[^/]+|vfile[^/]*|property-information|space-separated-tokens|comma-separated-tokens|trim-lines|trough|bail|devlop|decode-named-character-reference|character-entities[^/]*|ccount|zwitch|html-url-attributes|estree-util-is-identifier-name|is-plain-obj)\//.test(id)) return "vendor-markdown";
          return undefined;
        },
      },
    },
  },
});
