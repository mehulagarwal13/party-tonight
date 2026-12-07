import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BellPlus, BellRing } from "lucide-react";
import { Button } from "../../../components/ui/Button";
import { api } from "../../../lib/api";
import type { BlockedPerson } from "../../../lib/types";

/** Follow a host to hear about new parties, or a friend: two people who follow each other see which parties the other is going to. */
export function FollowButton({ username, name }: { username: string; name: string }) {
  const qc = useQueryClient();
  const list = useQuery({ queryKey: ["following"], queryFn: () => api<BlockedPerson[]>("/me/following"), retry: false });
  const following = list.data?.some((h) => h.username === username) ?? false;
  const change = useMutation({
    mutationFn: (on: boolean) => api(`/me/following/${encodeURIComponent(username)}`, { method: on ? "PUT" : "DELETE" }),
    onSuccess: () => { void qc.invalidateQueries({ queryKey: ["following"] }); void qc.invalidateQueries({ queryKey: ["u", username] }); },
  });
  if (!list.data) return null;
  return (
    <Button variant={following ? "outline" : "primary"} className="h-10 px-4 text-sm" aria-pressed={following} loading={change.isPending} onClick={() => change.mutate(!following)}>
      {following ? <BellRing aria-hidden className="size-4" /> : <BellPlus aria-hidden className="size-4" />}{following ? "Following" : `Follow ${name}`}
    </Button>
  );
}
