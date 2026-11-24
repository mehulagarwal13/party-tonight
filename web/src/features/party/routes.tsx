import type { RouteObject } from "react-router-dom";
import { PartyPage } from "./pages/PartyPage";

export const routes: RouteObject[] = [{ path: "/p/:slug", element: <PartyPage /> }];
