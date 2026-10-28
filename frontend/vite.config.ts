import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";
import type { Plugin } from "vite";
import { defineConfig } from "vitest/config";

// Two entry points: the admin app (index.html) and the small public registration page (public.html,
// served at /e/<slug>). They are separate bundles so attendees never download admin code.
// In production nginx serves public.html for /e/*; in development this plugin does the same.
function publicPageRewrite(): Plugin {
  return {
    name: "public-page-rewrite",
    configureServer(server) {
      server.middlewares.use((req, _res, next) => {
        if (req.url && /^\/e\/[^/?#]+/.test(req.url)) req.url = "/public.html";
        next();
      });
    },
  };
}

// The dev server proxies the API so the browser sees a single origin: session cookies and
// CSRF then work exactly as they will in production behind nginx. (No changeOrigin on purpose:
// Django compares the Origin header with the Host header.)
export default defineConfig({
  plugins: [react(), publicPageRewrite()],
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  build: {
    rollupOptions: {
      input: {
        main: fileURLToPath(new URL("./index.html", import.meta.url)),
        public: fileURLToPath(new URL("./public.html", import.meta.url)),
      },
    },
  },
  server: {
    port: 5173,
    // The object form matters: Vite's string shorthand turns changeOrigin ON, which rewrites the Host header
    // to 127.0.0.1:8000 and makes Django's CSRF origin check reject the browser's http://localhost:5173.
    proxy: {
      "/api": { target: "http://127.0.0.1:8000", changeOrigin: false },
      "/healthz": { target: "http://127.0.0.1:8000", changeOrigin: false },
    },
  },
  test: { environment: "node" },
});
