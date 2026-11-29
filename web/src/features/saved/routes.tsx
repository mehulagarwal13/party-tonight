import type { RouteObject } from "react-router-dom";
import { RequireAuth } from "../../app/auth";
import { lazyPage } from "../../app/lazyPage";

const SavedPage = lazyPage(() => import("./pages/SavedPage"), "SavedPage");

export const routes: RouteObject[] = [{ path: "/saved", element: <RequireAuth><SavedPage /></RequireAuth> }];
