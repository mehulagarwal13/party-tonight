import type { components } from "../../types/api";

export type Scope = "all" | "hosts" | "guests";
export type Period = "week" | "month" | "all";
export type Level = components["schemas"]["LevelOut"];
export type LeaderRow = components["schemas"]["LeaderRow"];
export type Leaderboard = components["schemas"]["LeaderboardOut"];
export type MyPoints = components["schemas"]["MyPointsOut"];
export type RedeemOut = components["schemas"]["RedeemOut"];

export const POINTS_KEY = ["points"] as const;
export const fmt = (n: number): string => n.toLocaleString("en-IN");
