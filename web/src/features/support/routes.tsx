import type { RouteObject } from "react-router-dom";
import { RequireAuth } from "../../app/auth";
import { lazyPage } from "../../app/lazyPage";

const HelpPage = lazyPage(() => import("./pages/HelpPage"), "HelpPage");
const NewMessagePage = lazyPage(() => import("./pages/MessagesPages"), "NewMessagePage");
const MessagesPage = lazyPage(() => import("./pages/MessagesPages"), "MessagesPage");
const ConversationPage = lazyPage(() => import("./pages/MessagesPages"), "ConversationPage");

export const routes: RouteObject[] = [
  { path: "/help", element: <HelpPage /> },
  { path: "/help/new", element: <RequireAuth><NewMessagePage /></RequireAuth> },
  { path: "/help/messages", element: <RequireAuth><MessagesPage /></RequireAuth> },
  { path: "/help/messages/:id", element: <RequireAuth><ConversationPage /></RequireAuth> },
];
