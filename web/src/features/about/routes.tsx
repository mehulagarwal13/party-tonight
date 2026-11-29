import type { RouteObject } from "react-router-dom";
import { lazyPage } from "../../app/lazyPage";

const AboutPage = lazyPage(() => import("./pages/AboutPage"), "AboutPage");

export const routes: RouteObject[] = [{ path: "/about", element: <AboutPage /> }];
