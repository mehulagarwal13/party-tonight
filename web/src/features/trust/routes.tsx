import type { RouteObject } from "react-router-dom";
import { RequireAuth } from "../../app/auth";
import { lazyPage } from "../../app/lazyPage";

const VerifyPage = lazyPage(() => import("./pages/VerifyPage"), "VerifyPage");

export const routes: RouteObject[] = [{ path: "/verify", element: <RequireAuth><VerifyPage /></RequireAuth> }];
