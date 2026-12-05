import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Button } from "../../../components/ui/Button";
import { Skeleton } from "../../../components/ui/Skeleton";
import { api, ApiError } from "../../../lib/api";
import { formatDateTime } from "../../../lib/datetime";
import type { SupportTicketOut } from "../../../lib/types";

const input = "w-full rounded-xl border border-border-strong/40 bg-background px-3 text-base outline-none focus:border-primary";
const CATS = [["booking", "A booking"], ["payment", "A payment or refund"], ["safety", "Safety"], ["account", "My account"], ["other", "Something else"]] as const;
const msg = (e: unknown) => (e instanceof ApiError ? e.message : "Something went wrong. Try again.");

export function NewMessagePage() {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const booking = params.get("booking");
  const [category, setCategory] = useState(params.get("category") ?? (booking ? "booking" : "other"));
  const [subject, setSubject] = useState("");
  const [text, setText] = useState("");
  const send = useMutation({
    mutationFn: () => api<SupportTicketOut>("/support", { method: "POST", body: JSON.stringify({ category, subject: subject.trim(), text: text.trim(), booking_id: booking }) }),
    onSuccess: (t) => navigate(`/help/messages/${t.id}`, { replace: true }),
  });
  return (
    <section className="mx-auto max-w-xl space-y-4 py-2">
      <Link to="/help" className="inline-flex min-h-11 items-center gap-1 text-sm text-muted hover:text-text"><ArrowLeft aria-hidden className="size-4" />Help</Link>
      <h1 className="text-3xl md:text-4xl">Write to us</h1>
      {category === "safety" && <p role="note" className="rounded-xl border border-warning p-3 text-sm">If you are in danger now, call 112 first.</p>}
      <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); send.mutate(); }}>
        <label className="block text-sm font-medium">What is it about?
          <select value={category} onChange={(e) => setCategory(e.target.value)} className={`${input} mt-1 h-12`}>{CATS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
        </label>
        {booking && <p className="text-sm text-muted">This message is about your booking, so we can see it.</p>}
        <label className="block text-sm font-medium">Subject<input value={subject} onChange={(e) => setSubject(e.target.value)} maxLength={120} className={`${input} mt-1 h-12`} /></label>
        <label className="block text-sm font-medium">Tell us what happened<textarea value={text} onChange={(e) => setText(e.target.value)} rows={6} maxLength={2000} className={`${input} mt-1 p-3`} /></label>
        {send.isError && <p role="alert" className="text-sm text-danger">{msg(send.error)}</p>}
        <Button type="submit" full loading={send.isPending} disabled={subject.trim().length < 3 || text.trim().length < 5}>Send</Button>
      </form>
    </section>
  );
}

export function MessagesPage() {
  const q = useQuery({ queryKey: ["support"], queryFn: () => api<SupportTicketOut[]>("/me/support") });
  return (
    <section className="mx-auto max-w-xl space-y-4 py-2">
      <Link to="/help" className="inline-flex min-h-11 items-center gap-1 text-sm text-muted hover:text-text"><ArrowLeft aria-hidden className="size-4" />Help</Link>
      <h1 className="text-3xl md:text-4xl">My messages</h1>
      {q.isPending && <Skeleton className="h-20" />}
      {q.data?.length === 0 && <p className="py-8 text-center text-muted">No messages yet. <Link to="/help/new" className="underline">Write to us</Link></p>}
      <ul className="space-y-2">{q.data?.map((t) => (
        <li key={t.id}><Link to={`/help/messages/${t.id}`} className="block rounded-2xl bg-surface p-4 shadow-soft ring-1 ring-border/60"><p className="font-medium">{t.subject}</p><p className="text-sm text-muted">{t.status === "answered" ? "We replied" : t.status === "open" ? "Waiting for us" : "Closed"} · {formatDateTime(t.updated_at)}</p></Link></li>
      ))}</ul>
    </section>
  );
}

export function ConversationPage() {
  const { id = "" } = useParams();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["support", id], queryFn: () => api<SupportTicketOut>(`/me/support/${id}`), retry: false, refetchInterval: 15_000 });
  const [text, setText] = useState("");
  const reply = useMutation({
    mutationFn: () => api<SupportTicketOut>(`/me/support/${id}/reply`, { method: "POST", body: JSON.stringify({ text: text.trim() }) }),
    onSuccess: (t) => { setText(""); qc.setQueryData(["support", id], t); void qc.invalidateQueries({ queryKey: ["support"] }); },
  });
  const t = q.data;
  if (q.isPending) return <Skeleton className="mt-6 h-48" />;
  if (!t) return <p className="py-16 text-center text-muted">Message not found.</p>;
  return (
    <section className="mx-auto max-w-xl space-y-4 py-2">
      <Link to="/help/messages" className="inline-flex min-h-11 items-center gap-1 text-sm text-muted hover:text-text"><ArrowLeft aria-hidden className="size-4" />My messages</Link>
      <h1 className="text-3xl">{t.subject}</h1>
      <ul className="space-y-2">{t.messages.map((m, i) => (
        <li key={i} className={`max-w-[85%] rounded-2xl px-4 py-2.5 text-sm ${m.from_staff ? "bg-surface shadow-soft ring-1 ring-border/60" : "ml-auto bg-accent text-on-accent"}`}><p className="whitespace-pre-line">{m.text}</p><p className={`mt-1 text-[11px] ${m.from_staff ? "text-muted" : "text-on-accent/70"}`}>{m.from_staff ? "Project Party" : "You"} · {formatDateTime(m.created_at)}</p></li>
      ))}</ul>
      {t.status === "closed" ? <p className="text-sm text-muted">This conversation is closed. <Link to="/help/new" className="underline">Write a new message</Link></p> : (
        <form className="space-y-2" onSubmit={(e) => { e.preventDefault(); reply.mutate(); }}>
          <textarea aria-label="Your reply" rows={3} value={text} onChange={(e) => setText(e.target.value)} maxLength={2000} className={`${input} p-3`} />
          {reply.isError && <p role="alert" className="text-sm text-danger">{msg(reply.error)}</p>}
          <Button type="submit" loading={reply.isPending} disabled={text.trim().length < 2}>Send</Button>
        </form>
      )}
    </section>
  );
}
