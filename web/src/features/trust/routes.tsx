import type { RouteObject } from "react-router-dom";
import { RequireAuth } from "../../app/auth";
import { VerifyPage } from "./pages/VerifyPage";

export const routes: RouteObject[] = [{ path: "/verify", element: <RequireAuth><VerifyPage /></RequireAuth> }];
