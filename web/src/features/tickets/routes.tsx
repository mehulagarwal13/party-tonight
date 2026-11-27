import type { RouteObject } from "react-router-dom";
import { RequireAuth } from "../../app/auth";
import { TicketPage } from "./pages/TicketPage";
import { TicketsPage } from "./pages/TicketsPage";

const guard = (el: React.ReactNode) => <RequireAuth>{el}</RequireAuth>;

export const routes: RouteObject[] = [
  { path: "/tickets", element: guard(<TicketsPage />) },
  { path: "/tickets/:id", element: guard(<TicketPage />) },
];
