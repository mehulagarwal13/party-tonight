import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { VitePWA } from "vite-plugin-pwa";
import { defineConfig } from "vitest/config";

// Static build (no SSR) so the same output can be wrapped by Capacitor later.
export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    // The installable app. Not loaded under test, where a service worker only gets in the way.
    ...(process.env.VITEST
      ? []
      : [
          VitePWA({
            registerType: "autoUpdate",
            manifest: {
              name: "Project Party",
              short_name: "Party",
              description: "Small parties with verified people.",
              theme_color: "#111111",
              background_color: "#f4eee3",
              display: "standalone",
              start_url: "/",
              icons: [
                { src: "/icons/icon-192.png", sizes: "192x192", type: "image/png" },
                { src: "/icons/icon-512.png", sizes: "512x512", type: "image/png", purpose: "any maskable" },
              ],
            },
            workbox: {
              importScripts: ["push-sw.js"], // phone alerts
        navigateFallbackDenylist: [/^\/api\//, /^\/media\//],
              runtimeCaching: [
                // A ticket must open at the door with no signal: try the network, fall back to the last copy.
                {
                  urlPattern: ({ url }) => /\/api\/v1\/me\/bookings/.test(url.pathname),
                  handler: "NetworkFirst",
                  options: { cacheName: "tickets", networkTimeoutSeconds: 4, expiration: { maxEntries: 30, maxAgeSeconds: 7 * 24 * 3600 } },
                },
                { urlPattern: ({ url }) => url.pathname.startsWith("/media/"), handler: "CacheFirst", options: { cacheName: "photos", expiration: { maxEntries: 120, maxAgeSeconds: 30 * 24 * 3600 } } },
              ],
            },
          }),
        ]),
  ],
  test: { environment: "node", env: { VITE_API_URL: "" } }, // tests never depend on a developer .env
});
