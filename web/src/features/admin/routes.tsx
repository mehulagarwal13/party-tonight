import type { RouteObject } from "react-router-dom";
import { RequireAuth, useAuth } from "../../app/auth";
import { lazyPage } from "../../app/lazyPage";

const AdminPage = lazyPage(() => import("./pages/AdminPage"), "AdminPage");

function AdminOnly() {
  const { user } = useAuth();
  return user?.role === "admin" ? <AdminPage /> : <p className="py-16 text-center text-muted">This page is for the Project Party team.</p>;
}

export const routes: RouteObject[] = [{ path: "/admin", element: <RequireAuth><AdminOnly /></RequireAuth> }];
