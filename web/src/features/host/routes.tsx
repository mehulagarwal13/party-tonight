import type { RouteObject } from "react-router-dom";
import { RequireAuth } from "../../app/auth";
import { HostDashboard } from "./pages/HostDashboard";
import { PartyEditor } from "./pages/PartyEditor";
import { ScanPage } from "./pages/ScanPage";

const guard = (el: React.ReactNode) => <RequireAuth>{el}</RequireAuth>;

export const routes: RouteObject[] = [
  { path: "/host", element: guard(<HostDashboard />) },
  { path: "/host/new", element: guard(<PartyEditor />) },
  { path: "/host/p/:id/edit", element: guard(<PartyEditor />) },
  { path: "/host/p/:id/scan", element: guard(<ScanPage />) },
];
