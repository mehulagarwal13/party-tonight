import type { RouteObject } from "react-router-dom";
import { RequireAuth } from "../../app/auth";
import { AskHostPage } from "./pages/AskHostPage";
import { InboxPage } from "./pages/InboxPage";
import { ThreadPage } from "./pages/ThreadPage";

const guard = (el: React.ReactNode) => <RequireAuth>{el}</RequireAuth>;

export const routes: RouteObject[] = [
  { path: "/messages", element: guard(<InboxPage />) },
  { path: "/messages/t/:id", element: guard(<ThreadPage />) },
  { path: "/messages/p/:slug", element: guard(<AskHostPage />) },
];
