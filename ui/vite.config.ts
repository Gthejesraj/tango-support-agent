import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// `--mode demo` builds a version with no server, for GitHub Pages (docs/demo).
export default defineConfig(({ mode }) => ({
  plugins: [react()],
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
  ...(mode === "demo" ? { base: "./", publicDir: "demo", build: { outDir: "../docs/demo", emptyOutDir: true, minify: false } } : {}),
}));
