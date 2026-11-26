import type { RouteObject } from "react-router-dom";
import { RequireAuth } from "../../app/auth";
import { NotificationsPage } from "./pages/NotificationsPage";

export const routes: RouteObject[] = [{ path: "/notifications", element: <RequireAuth><NotificationsPage /></RequireAuth> }];
