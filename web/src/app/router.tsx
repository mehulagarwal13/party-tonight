import { createBrowserRouter, type RouteObject } from "react-router-dom";

// Every src/features/<name>/routes.tsx exporting `routes` is mounted automatically,
// so adding a screen never needs an edit to this file.
const modules = import.meta.glob<{ routes: RouteObject[] }>("../features/*/routes.tsx", {
  eager: true,
});

export const router = createBrowserRouter([
  ...Object.values(modules).flatMap((m) => m.routes),
  { path: "*", element: <p className="p-4">Page not found.</p> },
]);
