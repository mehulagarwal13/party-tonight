import { useQuery } from "@tanstack/react-query";
import { api } from "./api";

/** Which optional features the team has switched on for this person. While loading (or if the
 *  request fails) everything counts as on, so a slow network never hides a working feature. */
export function useFlag(key: string): boolean {
  const q = useQuery({ queryKey: ["flags"], queryFn: () => api<Record<string, boolean>>("/flags"), staleTime: 60_000, retry: false });
  return q.data?.[key] ?? true;
}
