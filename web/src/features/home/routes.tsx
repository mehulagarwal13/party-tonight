import type { RouteObject } from "react-router-dom";
import { RequireAuth } from "../../app/auth";
import { lazyPage } from "../../app/lazyPage";

const HubPage = lazyPage(() => import("./pages/HubPage"), "HubPage");

// The Profile tab lands here; the profile editor lives at /me/edit (features/profile).
export const routes: RouteObject[] = [{ path: "/me", element: <RequireAuth><HubPage /></RequireAuth> }];
