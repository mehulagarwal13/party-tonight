import type { RouteObject } from "react-router-dom";
import { RequireAuth } from "../../app/auth";
import { SavedPage } from "./pages/SavedPage";

export const routes: RouteObject[] = [{ path: "/saved", element: <RequireAuth><SavedPage /></RequireAuth> }];
