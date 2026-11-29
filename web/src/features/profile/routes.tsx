import type { RouteObject } from "react-router-dom";
import { RequireAuth } from "../../app/auth";
import { lazyPage } from "../../app/lazyPage";

const MyProfilePage = lazyPage(() => import("./pages/MyProfilePage"), "MyProfilePage");
const BlockedPage = lazyPage(() => import("./pages/BlockedPage"), "BlockedPage");
const PublicProfilePage = lazyPage(() => import("./pages/PublicProfilePage"), "PublicProfilePage");

export const routes: RouteObject[] = [
  { path: "/me", element: <RequireAuth><MyProfilePage /></RequireAuth> },
  { path: "/blocked", element: <RequireAuth><BlockedPage /></RequireAuth> },
  { path: "/u/:username", element: <PublicProfilePage /> },
];
