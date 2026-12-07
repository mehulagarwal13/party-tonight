import { createBrowserRouter, type RouteObject } from "react-router-dom";
import { Layout } from "./Layout";
import { AppError, NotFound } from "./NotFound";

// Every src/features/<name>/routes.tsx exporting `routes` is mounted automatically,
// so adding a screen never needs an edit to this file.
const modules = import.meta.glob<{ routes: RouteObject[] }>("../features/*/routes.tsx", { eager: true });

export const router = createBrowserRouter([
  {
    element: <Layout />,
    children: [
      {
        // A screen that crashes, or fails to download, shows this inside the normal frame
        // instead of the router's bare error page.
        errorElement: <AppError />,
        children: [...Object.values(modules).flatMap((m) => m.routes), { path: "*", element: <NotFound /> }],
      },
    ],
  },
]);
