import type { RouteObject } from "react-router-dom";
import { RequireAuth } from "../../app/auth";
import { lazyPage } from "../../app/lazyPage";

const HostDashboard = lazyPage(() => import("./pages/HostDashboard"), "HostDashboard");
const GuestListPage = lazyPage(() => import("./pages/GuestListPage"), "GuestListPage");
const PartyEditor = lazyPage(() => import("./pages/PartyEditor"), "PartyEditor");
const PartyRoom = lazyPage(() => import("./pages/PartyRoom"), "PartyRoom");
const EarningsPage = lazyPage(() => import("./pages/EarningsPage"), "EarningsPage");
const HelpingPage = lazyPage(() => import("./pages/HelpingPage"), "HelpingPage");
const CodesPage = lazyPage(() => import("./pages/CodesPage"), "CodesPage");
const DoorPage = lazyPage(() => import("./pages/DoorPage"), "DoorPage");
const ScanPage = lazyPage(() => import("./pages/ScanPage"), "ScanPage");

const guard = (el: React.ReactNode) => <RequireAuth>{el}</RequireAuth>;

export const routes: RouteObject[] = [
  { path: "/host", element: guard(<HostDashboard />) },
  { path: "/host/earnings", element: guard(<EarningsPage />) },
  { path: "/helping", element: guard(<HelpingPage />) },
  { path: "/host/codes", element: guard(<CodesPage />) },
  { path: "/host/new", element: guard(<PartyEditor />) },
  { path: "/host/p/:id/edit", element: guard(<PartyEditor />) },
  { path: "/host/p/:id", element: guard(<PartyRoom />) },
  { path: "/host/p/:id/guests", element: guard(<GuestListPage />) },
  { path: "/host/p/:id/scan", element: guard(<ScanPage />) },
  { path: "/door/:token", element: <DoorPage /> }, // no sign-in: the secret in the link is the key
];
