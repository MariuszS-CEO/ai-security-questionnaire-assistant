import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// During development the API runs on :8000; the dev server proxies /api and /health to it.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": process.env.VITE_API_PROXY ?? "http://localhost:8000",
      "/health": process.env.VITE_API_PROXY ?? "http://localhost:8000",
    },
  },
});
