import type { RouteObject } from "react-router-dom";
import { RequireAuth } from "../../app/auth";
import { CheckoutPage } from "./pages/CheckoutPage";

export const routes: RouteObject[] = [{ path: "/p/:slug/book", element: <RequireAuth><CheckoutPage /></RequireAuth> }];
