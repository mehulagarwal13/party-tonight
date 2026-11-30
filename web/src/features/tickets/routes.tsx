import type { RouteObject } from "react-router-dom";
import { RequireAuth } from "../../app/auth";
import { lazyPage } from "../../app/lazyPage";

const TicketPage = lazyPage(() => import("./pages/TicketPage"), "TicketPage");
const ReceiptPage = lazyPage(() => import("./pages/ReceiptPage"), "ReceiptPage");
const TicketsPage = lazyPage(() => import("./pages/TicketsPage"), "TicketsPage");

const guard = (el: React.ReactNode) => <RequireAuth>{el}</RequireAuth>;

export const routes: RouteObject[] = [
  { path: "/tickets", element: guard(<TicketsPage />) },
  { path: "/tickets/:id", element: guard(<TicketPage />) },
  { path: "/tickets/:id/receipt", element: guard(<ReceiptPage />) },
];
