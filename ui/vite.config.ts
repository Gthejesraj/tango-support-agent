import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// `--mode demo` builds a page with no server into docs/, which GitHub Pages serves.
// It uses a live model when the host page sets window.hostModel, and hand-written rules anywhere else.
export default defineConfig(({ mode }) => ({
  plugins: [react()],
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
  ...(mode === "demo" ? { base: "./", publicDir: "demo", build: { outDir: "../docs", emptyOutDir: false, minify: false, rollupOptions: { output: { entryFileNames: "app/app.js", assetFileNames: "app/[name][extname]" } } } } : {}),
}));
