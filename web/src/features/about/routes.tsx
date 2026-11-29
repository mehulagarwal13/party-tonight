import type { RouteObject } from "react-router-dom";
import { AboutPage } from "./pages/AboutPage";

export const routes: RouteObject[] = [{ path: "/about", element: <AboutPage /> }];
