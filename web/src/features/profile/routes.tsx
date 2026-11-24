import type { RouteObject } from "react-router-dom";
import { RequireAuth } from "../../app/auth";
import { MyProfilePage } from "./pages/MyProfilePage";
import { PublicProfilePage } from "./pages/PublicProfilePage";

export const routes: RouteObject[] = [
  { path: "/me", element: <RequireAuth><MyProfilePage /></RequireAuth> },
  { path: "/u/:username", element: <PublicProfilePage /> },
];
