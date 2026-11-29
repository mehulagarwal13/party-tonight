import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Send, ShieldCheck } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Avatar } from "../../../components/ui/Avatar";
import { Skeleton } from "../../../components/ui/Skeleton";
import { useT } from "../../../i18n";
import { api, ApiError } from "../../../lib/api";
import type { ThreadOut } from "../../../lib/types";

const time = (iso: string) => new Date(iso).toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" });

/** The composer on its own: used for a brand-new thread and inside an open one. */
export function Composer({ onSend, canShare }: { onSend: (body: string) => Promise<unknown>; canShare: boolean }) {
  const t = useT();
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const send = useMutation({
    mutationFn: () => onSend(text.trim()),
    onSuccess: () => { setText(""); setError(null); },
    onError: (e) => setError(e instanceof ApiError ? e.message : "Could not send. Try again."),
  });
  const ready = text.trim().length > 0 && !send.isPending;
  return (
    <form className="space-y-2" onSubmit={(e) => { e.preventDefault(); if (ready) send.mutate(); }}>
      {!canShare && <p className="flex items-start gap-2 text-xs text-muted"><ShieldCheck aria-hidden className="mt-0.5 size-4 shrink-0" />Phone numbers, emails and links can be shared once the booking is confirmed. Chatting here keeps everyone safe.</p>}
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      <div className="flex items-end gap-2">
        <textarea
          aria-label="Your message"
          value={text}
          maxLength={1000}
          rows={1}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); if (ready) send.mutate(); } }}
          placeholder={t("messages.write")}
          className="max-h-32 min-h-12 flex-1 resize-none rounded-2xl border border-border-strong/40 bg-surface px-4 py-3 text-base shadow-soft outline-none transition focus:border-primary focus:ring-4 focus:ring-primary/10"
        />
        <button type="submit" disabled={!ready} aria-label={t("messages.send")} className="grid size-12 shrink-0 place-items-center rounded-2xl bg-primary text-on-primary shadow-soft transition active:scale-95 disabled:opacity-40">
          <Send aria-hidden className="size-5" />
        </button>
      </div>
    </form>
  );
}

/** An open conversation: the messages (refreshed every few seconds while the tab is visible). */
export function ThreadView({ threadId }: { threadId: string }) {
  const qc = useQueryClient();
  const q = useQuery({
    queryKey: ["thread", threadId],
    queryFn: () => api<ThreadOut>(`/messages/threads/${threadId}`),
    refetchInterval: 5000,
    retry: false,
  });
  const end = useRef<HTMLDivElement>(null);
  const count = q.data?.messages.length ?? 0;
  useEffect(() => { end.current?.scrollIntoView({ block: "end" }); }, [count]);
  const refresh = () => {
    void qc.invalidateQueries({ queryKey: ["thread", threadId] });
    void qc.invalidateQueries({ queryKey: ["messages"] });
  };

  if (q.isPending) return <Skeleton className="h-64" />;
  if (q.isError && !q.data) return <p className="py-16 text-center text-muted">Conversation not found.</p>;
  const t = q.data!;
  return (
    <section className="mx-auto flex max-w-2xl flex-col gap-4 py-2">
      <header className="flex items-center gap-3 rounded-3xl bg-surface p-3 shadow-soft ring-1 ring-border/60">
        <Avatar url={t.other_photo_url} name={t.other_first_name} size={44} />
        <div className="min-w-0 leading-tight">
          <p className="font-medium">{t.other_first_name}{t.i_am_host ? " · guest" : " · host"}</p>
          {t.party_slug ? <Link to={`/p/${t.party_slug}`} className="block truncate text-sm text-muted underline">{t.party_title}</Link> : <p className="truncate text-sm text-muted">{t.party_title}</p>}
        </div>
      </header>
      <ul className="flex min-h-48 flex-col gap-2" aria-live="polite" aria-label="Messages">
        {t.messages.map((m) => (
          <li key={m.id} className={`max-w-[82%] rounded-3xl px-4 py-2.5 ${m.mine ? "self-end rounded-br-lg bg-primary text-on-primary" : "self-start rounded-bl-lg bg-surface shadow-soft ring-1 ring-border/60"}`}>
            <p className="whitespace-pre-wrap break-words text-[15px] leading-snug">{m.body}</p>
            <p className={`mt-1 text-[11px] ${m.mine ? "text-on-primary/60" : "text-muted"}`}>{time(m.created_at)}</p>
          </li>
        ))}
        <div ref={end} />
      </ul>
      <Composer canShare={t.can_share_contact} onSend={async (body) => { await api(`/messages/threads/${threadId}`, { method: "POST", body: JSON.stringify({ body }) }); refresh(); }} />
    </section>
  );
}
