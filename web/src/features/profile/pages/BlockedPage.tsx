import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, ShieldOff } from "lucide-react";
import { Link } from "react-router-dom";
import { Avatar } from "../../../components/ui/Avatar";
import { Button } from "../../../components/ui/Button";
import { Skeleton } from "../../../components/ui/Skeleton";
import { api } from "../../../lib/api";
import type { BlockedPerson } from "../../../lib/types";

export function BlockedPage() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["blocks"], queryFn: () => api<BlockedPerson[]>("/me/blocks") });
  const unblock = useMutation({
    mutationFn: (username: string) => api(`/me/blocks/${encodeURIComponent(username)}`, { method: "DELETE" }),
    onSuccess: () => { void qc.invalidateQueries({ queryKey: ["blocks"] }); void qc.invalidateQueries({ queryKey: ["feed"] }); },
  });
  return (
    <section className="mx-auto max-w-xl space-y-5 py-2">
      <Link to="/me" className="inline-flex min-h-11 items-center gap-1 text-sm text-muted hover:text-text"><ArrowLeft aria-hidden className="size-4" />Profile</Link>
      <h1 className="text-3xl md:text-4xl">Blocked people</h1>
      <p className="text-sm text-muted">Blocked people cannot book your parties or message you, and you will not see their parties. They are not told.</p>
      {q.isPending && <Skeleton className="h-20" />}
      {q.data?.length === 0 && <div className="space-y-2 py-10 text-center"><ShieldOff aria-hidden className="mx-auto size-10 text-muted" /><p className="font-serif text-xl">Nobody blocked</p></div>}
      <ul className="space-y-2.5">
        {q.data?.map((b) => (
          <li key={b.username} className="flex items-center gap-3 rounded-2xl bg-surface p-3 shadow-soft ring-1 ring-border/60">
            <Avatar url={b.photo_url} name={b.first_name} size={44} />
            <div className="min-w-0 flex-1 leading-tight"><p className="font-medium">{b.first_name}</p><p className="truncate text-xs text-muted">@{b.username}</p></div>
            <Button variant="outline" className="h-10 px-4 text-sm" loading={unblock.isPending && unblock.variables === b.username} onClick={() => unblock.mutate(b.username)}>Unblock</Button>
          </li>
        ))}
      </ul>
    </section>
  );
}
