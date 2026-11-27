import type { RouteObject } from "react-router-dom";
import { Legal, PAGES } from "./pages/Legal";

export const routes: RouteObject[] = Object.keys(PAGES).map((slug) => ({ path: `/${slug}`, element: <Legal slug={slug} /> }));
