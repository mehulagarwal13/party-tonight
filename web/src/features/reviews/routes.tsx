import type { RouteObject } from "react-router-dom";
import { RequireAuth } from "../../app/auth";
import { RateGuestsPage } from "./pages/RateGuestsPage";

export const routes: RouteObject[] = [{ path: "/host/p/:id/review", element: <RequireAuth><RateGuestsPage /></RequireAuth> }];
