import type { RouteObject } from "react-router-dom";
import { lazyPage } from "../../app/lazyPage";

const LeaderboardPage = lazyPage(() => import("./pages/LeaderboardPage"), "LeaderboardPage");

// Public: anyone can see who is at the top. Signing in adds "where am I".
export const routes: RouteObject[] = [{ path: "/leaderboard", element: <LeaderboardPage /> }];
