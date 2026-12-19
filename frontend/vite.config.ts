import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// In development, /api calls are forwarded to the FastAPI backend on port 8000.
// 127.0.0.1 (not "localhost"): on Windows, Node resolves localhost to IPv6 ::1 first,
// while uvicorn listens on IPv4, which breaks the proxy. Override with DEALPILOT_API_URL.
declare const process: { env: Record<string, string | undefined> }; // Node global (no @types/node needed)
const apiTarget = process.env.DEALPILOT_API_URL ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    strictPort: true,
    proxy: { "/api": apiTarget },
  },
  test: {
    environment: "node",
    include: ["src/**/*.test.ts"],
  },
});
