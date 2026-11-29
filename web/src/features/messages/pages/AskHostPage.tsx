import { useQuery } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Avatar } from "../../../components/ui/Avatar";
import { Skeleton } from "../../../components/ui/Skeleton";
import { api } from "../../../lib/api";
import type { PartyPublic, ThreadRef } from "../../../lib/types";
import { Composer, ThreadView } from "../components/ThreadView";

/** "Ask the host": opens my existing thread for this party, or starts one with the first message. */
export function AskHostPage() {
  const { slug = "" } = useParams();
  const navigate = useNavigate();
  const party = useQuery({ queryKey: ["party", slug], queryFn: () => api<PartyPublic>(`/parties/${encodeURIComponent(slug)}`), retry: false });
  const existing = useQuery({
    queryKey: ["messages", "by-party", party.data?.id],
    queryFn: () => api<ThreadRef>(`/messages/by-party/${party.data!.id}`),
    enabled: !!party.data,
  });
  if (party.isPending || (party.data && existing.isPending)) return <Skeleton className="mt-6 h-48" />;
  if (!party.data) return <p className="py-16 text-center text-muted">Party not found.</p>;
  const p = party.data;
  if (existing.data?.id) return <div className="mx-auto max-w-2xl"><Link to={`/p/${slug}`} className="inline-flex min-h-11 items-center gap-1 text-sm text-muted"><ArrowLeft aria-hidden className="size-4" />Back to the party</Link><ThreadView threadId={existing.data.id} /></div>;
  return (
    <section className="mx-auto max-w-2xl space-y-5 py-2">
      <Link to={`/p/${slug}`} className="inline-flex min-h-11 items-center gap-1 text-sm text-muted hover:text-text"><ArrowLeft aria-hidden className="size-4" />Back to the party</Link>
      <div className="flex items-center gap-3 rounded-3xl bg-surface p-4 shadow-soft ring-1 ring-border/60">
        <Avatar url={p.host.photo_url} name={p.host.first_name} size={56} />
        <div className="leading-tight"><p className="text-sm text-muted">Ask the host</p><h1 className="font-serif text-2xl">{p.host.first_name}</h1><p className="text-sm text-muted">about {p.title}</p></div>
      </div>
      <p className="text-sm text-muted">Hosts usually reply within a few hours. Ask about the venue, the crowd, food or anything else.</p>
      <Composer
        canShare={false}
        onSend={async (body) => {
          const made = await api<ThreadRef>(`/parties/${p.id}/messages`, { method: "POST", body: JSON.stringify({ body }) });
          navigate(`/messages/t/${made.id}`, { replace: true });
        }}
      />
    </section>
  );
}
