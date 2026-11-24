import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// Static build (no SSR) so the same output can be wrapped by Capacitor later.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  test: { environment: "node" },
});
