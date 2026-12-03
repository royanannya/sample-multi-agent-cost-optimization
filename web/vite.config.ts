import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The FastAPI backend (api/server.py) runs on :8000. Proxy /api there so the
// browser talks to a single origin in dev and SSE streaming works cleanly.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: "http://localhost:8000",
        changeOrigin: true,
      },
    },
  },
});
