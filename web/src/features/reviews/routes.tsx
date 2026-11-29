import type { RouteObject } from "react-router-dom";
import { RequireAuth } from "../../app/auth";
import { lazyPage } from "../../app/lazyPage";

const RateGuestsPage = lazyPage(() => import("./pages/RateGuestsPage"), "RateGuestsPage");

export const routes: RouteObject[] = [{ path: "/host/p/:id/review", element: <RequireAuth><RateGuestsPage /></RequireAuth> }];
