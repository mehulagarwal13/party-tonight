import { useQuery } from "@tanstack/react-query";
import { MessageCircle } from "lucide-react";
import { Link } from "react-router-dom";
import { Avatar } from "../../../components/ui/Avatar";
import { Skeleton } from "../../../components/ui/Skeleton";
import { useT } from "../../../i18n";
import { api } from "../../../lib/api";
import type { ThreadRow } from "../../../lib/types";

const when = (iso: string | null) =>
  iso ? new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }) : "";

export function InboxPage() {
  const t = useT();
  const q = useQuery({ queryKey: ["messages", "inbox"], queryFn: () => api<ThreadRow[]>("/messages/threads"), refetchInterval: 15_000 });
  return (
    <section className="mx-auto max-w-2xl space-y-5 py-2">
      <h1 className="text-4xl">{t("messages.title")}</h1>
      {q.isPending && <div className="space-y-3"><Skeleton className="h-20" /><Skeleton className="h-20" /></div>}
      {q.isError && !q.data && <p role="alert" className="text-danger">Could not load your messages. <button className="underline" onClick={() => void q.refetch()}>Try again</button></p>}
      {q.data?.length === 0 && (
        <div className="mx-auto max-w-sm space-y-3 py-14 text-center">
          <div aria-hidden className="mx-auto grid size-20 place-items-center rounded-full bg-surface shadow-soft ring-1 ring-border/60"><MessageCircle className="size-9 text-muted" /></div>
          <p className="font-serif text-2xl">{t("messages.empty")}</p>
          <p className="text-sm text-muted">{t("messages.emptyText")}</p>
        </div>
      )}
      <ul className="space-y-2.5">
        {q.data?.map((t) => (
          <li key={t.id}>
            <Link to={`/messages/t/${t.id}`} className="flex items-center gap-3 rounded-3xl bg-surface p-3 shadow-soft ring-1 ring-border/60 transition hover:shadow-lift active:scale-[0.99]">
              <Avatar url={t.other_photo_url} name={t.other_first_name} size={48} />
              <div className="min-w-0 flex-1 leading-tight">
                <p className="flex items-baseline justify-between gap-2"><span className={`truncate ${t.unread ? "font-semibold" : "font-medium"}`}>{t.other_first_name}<span className="font-normal text-muted"> · {t.i_am_host ? "guest" : "host"}</span></span><span className="shrink-0 text-xs text-muted">{when(t.last_message_at)}</span></p>
                <p className="truncate text-xs text-muted">{t.party_title}</p>
                <p className={`mt-0.5 truncate text-sm ${t.unread ? "font-medium text-text" : "text-muted"}`}>{t.last_message}</p>
              </div>
              {t.unread > 0 && <span aria-label={`${t.unread} unread`} className="grid min-w-6 place-items-center rounded-full bg-danger px-1.5 py-0.5 text-xs font-semibold text-white">{t.unread}</span>}
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
