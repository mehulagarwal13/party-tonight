import type { RouteObject } from "react-router-dom";
import { RequireAuth } from "../../app/auth";
import { lazyPage } from "../../app/lazyPage";

const NotificationsPage = lazyPage(() => import("./pages/NotificationsPage"), "NotificationsPage");

export const routes: RouteObject[] = [{ path: "/notifications", element: <RequireAuth><NotificationsPage /></RequireAuth> }];
