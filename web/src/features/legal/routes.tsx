import type { RouteObject } from "react-router-dom";
import { lazyPage } from "../../app/lazyPage";

const Legal = lazyPage(() => import("./pages/Legal"), "Legal");

// The page names are listed here (not read from the page) so the page itself can load on demand.
export const SLUGS = ["terms", "privacy", "host-agreement", "community", "alcohol", "safety", "refunds", "grievance"];

export const routes: RouteObject[] = SLUGS.map((slug) => ({ path: `/${slug}`, element: <Legal slug={slug} /> }));
