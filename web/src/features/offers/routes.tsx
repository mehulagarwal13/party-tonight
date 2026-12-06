import type { RouteObject } from "react-router-dom";
import { OfferPage } from "./pages/OfferPage";

export const routes: RouteObject[] = [{ path: "/offers/:id", element: <OfferPage /> }];
