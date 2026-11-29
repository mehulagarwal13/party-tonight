import type { RouteObject } from "react-router-dom";
import { RequireAuth } from "../../app/auth";
import { HostDashboard } from "./pages/HostDashboard";
import { GuestListPage } from "./pages/GuestListPage";
import { PartyEditor } from "./pages/PartyEditor";
import { PartyRoom } from "./pages/PartyRoom";
import { DoorPage } from "./pages/DoorPage";
import { ScanPage } from "./pages/ScanPage";

const guard = (el: React.ReactNode) => <RequireAuth>{el}</RequireAuth>;

export const routes: RouteObject[] = [
  { path: "/host", element: guard(<HostDashboard />) },
  { path: "/host/new", element: guard(<PartyEditor />) },
  { path: "/host/p/:id/edit", element: guard(<PartyEditor />) },
  { path: "/host/p/:id", element: guard(<PartyRoom />) },
  { path: "/host/p/:id/guests", element: guard(<GuestListPage />) },
  { path: "/host/p/:id/scan", element: guard(<ScanPage />) },
  { path: "/door/:token", element: <DoorPage /> }, // no sign-in: the secret in the link is the key
];
