import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, BellRing } from "lucide-react";
import { Link } from "react-router-dom";
import { Avatar } from "../../../components/ui/Avatar";
import { Skeleton } from "../../../components/ui/Skeleton";
import { api } from "../../../lib/api";
import type { BlockedPerson } from "../../../lib/types";
import { FollowButton } from "../components/FollowButton";

export function FollowingPage() {
  const q = useQuery({ queryKey: ["following"], queryFn: () => api<BlockedPerson[]>("/me/following") });
  return (
    <section className="mx-auto max-w-xl space-y-5 py-2">
      <Link to="/me" className="inline-flex min-h-11 items-center gap-1 text-sm text-muted hover:text-text"><ArrowLeft aria-hidden className="size-4" />Profile</Link>
      <h1 className="text-3xl md:text-4xl">People you follow</h1>
      <p className="text-sm text-muted">You hear when a host you follow puts a new party on sale. People who follow you back are friends: you see which parties each other is going to.</p>
      {q.isPending && <Skeleton className="h-20" />}
      {q.data?.length === 0 && <div className="space-y-2 py-10 text-center"><BellRing aria-hidden className="mx-auto size-10 text-muted" /><p className="font-serif text-xl">Not following anyone yet</p><p className="text-sm text-muted">Open someone's profile and tap Follow.</p></div>}
      <ul className="space-y-2.5">
        {q.data?.map((h) => (
          <li key={h.username} className="flex items-center gap-3 rounded-2xl bg-surface p-3 shadow-soft ring-1 ring-border/60">
            <Link to={`/u/${h.username}`} className="flex min-w-0 flex-1 items-center gap-3"><Avatar url={h.photo_url} name={h.first_name} size={44} /><span className="min-w-0 leading-tight"><span className="block font-medium">{h.first_name}</span><span className="block truncate text-xs text-muted">@{h.username}</span></span></Link>
            <FollowButton username={h.username} name={h.first_name} />
          </li>
        ))}
      </ul>
    </section>
  );
}
