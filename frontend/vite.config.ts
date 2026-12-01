/// <reference types="vitest" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The API runs on the coach's own machine (spec 6.1). The dev server forwards /api to it.
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: { "/api": process.env.POSTURE_LAB_API ?? "http://localhost:8000" },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
  },
});
