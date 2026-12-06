import type { RouteObject } from "react-router-dom";
import { RequireAuth } from "../../app/auth";
import { lazyPage } from "../../app/lazyPage";

const MyProfilePage = lazyPage(() => import("./pages/MyProfilePage"), "MyProfilePage");
const FollowingPage = lazyPage(() => import("./pages/FollowingPage"), "FollowingPage");
const BlockedPage = lazyPage(() => import("./pages/BlockedPage"), "BlockedPage");
const PublicProfilePage = lazyPage(() => import("./pages/PublicProfilePage"), "PublicProfilePage");

export const routes: RouteObject[] = [
  { path: "/me/edit", element: <RequireAuth><MyProfilePage /></RequireAuth> }, // the hub (features/home) owns /me
  { path: "/following", element: <RequireAuth><FollowingPage /></RequireAuth> },
  { path: "/blocked", element: <RequireAuth><BlockedPage /></RequireAuth> },
  { path: "/u/:username", element: <PublicProfilePage /> },
];
