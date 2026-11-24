import { createBrowserRouter, type RouteObject } from "react-router-dom";
import { Layout } from "./Layout";

// Every src/features/<name>/routes.tsx exporting `routes` is mounted automatically,
// so adding a screen never needs an edit to this file.
const modules = import.meta.glob<{ routes: RouteObject[] }>("../features/*/routes.tsx", { eager: true });

export const router = createBrowserRouter([
  {
    element: <Layout />,
    children: [
      ...Object.values(modules).flatMap((m) => m.routes),
      { path: "*", element: <p className="py-10 text-center text-muted">Page not found.</p> },
    ],
  },
]);
