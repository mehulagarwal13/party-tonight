import type { RouteObject } from "react-router-dom";
import { RequireAuth } from "../../app/auth";
import { lazyPage } from "../../app/lazyPage";

const CheckoutPage = lazyPage(() => import("./pages/CheckoutPage"), "CheckoutPage");

export const routes: RouteObject[] = [{ path: "/p/:slug/book", element: <RequireAuth><CheckoutPage /></RequireAuth> }];
