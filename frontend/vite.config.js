import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Added to production builds only: the dev server needs inline scripts for hot reload.
// Inline styles are allowed because the charts set style attributes.
const csp = {
  name: "csp",
  apply: "build",
  transformIndexHtml: () => [{
    tag: "meta",
    injectTo: "head-prepend",
    attrs: {
      "http-equiv": "Content-Security-Policy",
      content: "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
        + "connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'",
    },
  }],
};

const proxy = { "/api": process.env.API_URL || "http://127.0.0.1:8000" };

export default defineConfig({
  plugins: [react(), tailwindcss(), csp],
  server: { port: 5173, strictPort: true, proxy },
  preview: { port: 5173, strictPort: true, proxy },
});
