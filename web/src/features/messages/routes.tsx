import type { RouteObject } from "react-router-dom";
import { RequireAuth } from "../../app/auth";
import { lazyPage } from "../../app/lazyPage";

const AskHostPage = lazyPage(() => import("./pages/AskHostPage"), "AskHostPage");
const InboxPage = lazyPage(() => import("./pages/InboxPage"), "InboxPage");
const ThreadPage = lazyPage(() => import("./pages/ThreadPage"), "ThreadPage");

const guard = (el: React.ReactNode) => <RequireAuth>{el}</RequireAuth>;

export const routes: RouteObject[] = [
  { path: "/messages", element: guard(<InboxPage />) },
  { path: "/messages/t/:id", element: guard(<ThreadPage />) },
  { path: "/messages/p/:slug", element: guard(<AskHostPage />) },
];
