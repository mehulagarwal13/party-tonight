import type { RouteObject } from "react-router-dom";
import { RequireAuth } from "../../app/auth";
import { lazyPage } from "../../app/lazyPage";

const MyAgreementsPage = lazyPage(() => import("./MyAgreementsPage"), "MyAgreementsPage");

export const routes: RouteObject[] = [{ path: "/me/agreements", element: <RequireAuth><MyAgreementsPage /></RequireAuth> }];
