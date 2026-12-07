import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Gift, LifeBuoy, Megaphone, Receipt, Users } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Button } from "../../../components/ui/Button";
import { Card } from "../../../components/ui/Card";
import { api, ApiError } from "../../../lib/api";
import { useFlag } from "../../../lib/flags";
import type { AnnouncementOut, BookingDetail } from "../../../lib/types";

const fail = (e: unknown) => (e instanceof ApiError ? e.message : "Something went wrong. Try again.");

/** Names for the other seats: the host sees them, so nobody turns up as a stranger. */
function Names({ b }: { b: BookingDetail }) {
  const qc = useQueryClient();
  const others = b.quantity - 1;
  const [names, setNames] = useState<string[]>(Array.from({ length: others }, (_, i) => b.companions[i] ?? ""));
  const [saved, setSaved] = useState(false);
  const save = useMutation({
    mutationFn: () => api<BookingDetail>(`/me/bookings/${b.id}/companions`, { method: "PUT", body: JSON.stringify({ names: names.map((n) => n.trim()).filter(Boolean) }) }),
    onSuccess: (out) => { qc.setQueryData(["booking", b.id], out); setSaved(true); },
  });
  if (others < 1) return null;
  return (
    <Card className="space-y-3">
      <p className="flex items-center gap-2 font-medium"><Users aria-hidden className="size-5" />Who is coming with you?</p>
      <p className="text-sm text-muted">Add their first names so the host knows who to expect.</p>
      {names.map((n, i) => (
        <input key={i} aria-label={`Guest ${i + 2} name`} placeholder={`Guest ${i + 2}`} value={n} maxLength={60} onChange={(e) => { setSaved(false); setNames(names.map((x, j) => (j === i ? e.target.value : x))); }} className="h-11 w-full rounded-xl border border-border-strong/40 bg-background px-3 text-base outline-none focus:border-primary" />
      ))}
      {save.isError && <p role="alert" className="text-sm text-danger">{fail(save.error)}</p>}
      <Button variant="outline" loading={save.isPending} onClick={() => save.mutate()}>{saved ? "Saved" : "Save names"}</Button>
    </Card>
  );
}

/** Hand the ticket to a friend. Once only, a gift: the old QR code stops working at once. */
function Transfer({ b }: { b: BookingDetail }) {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [to, setTo] = useState("");
  const send = useMutation({
    mutationFn: () => api(`/me/bookings/${b.id}/transfer`, { method: "POST", body: JSON.stringify({ username: to.trim().replace(/^@/, "") }) }),
    // The ticket is theirs now and this page can no longer load it: leave it, so the old QR code
    // is not left on screen looking valid.
    onSuccess: () => {
      qc.removeQueries({ queryKey: ["booking", b.id] });
      void qc.invalidateQueries({ queryKey: ["my-bookings"] });
      window.alert(`Sent. The ticket now belongs to @${to.trim().replace(/^@/, "")}.`);
      navigate("/tickets", { replace: true });
    },
  });
  const on = useFlag("transfers");
  if (!b.can_transfer || !on) return null;
  if (!open) return <Button variant="outline" full onClick={() => setOpen(true)}><Gift aria-hidden className="size-4" />Give this ticket to a friend</Button>;
  return (
    <form className="space-y-3 rounded-2xl border border-border-strong/40 p-4" onSubmit={(e) => { e.preventDefault(); if (window.confirm(`Give this ticket to @${to.trim().replace(/^@/, "")}? You will not be able to use it or get a refund afterwards.`)) send.mutate(); }}>
      <p className="font-medium">Give this ticket to a friend</p>
      <p className="text-sm text-muted">Their Project Party username. They must be verified. The ticket moves once, your QR code stops working, and a ticket you give away cannot be cancelled for a refund.</p>
      <input aria-label="Friend's username" placeholder="@username" value={to} onChange={(e) => setTo(e.target.value)} autoCapitalize="none" className="h-11 w-full rounded-xl border border-border-strong/40 bg-background px-3 text-base outline-none focus:border-primary" />
      {send.isError && <p role="alert" className="text-sm text-danger">{fail(send.error)}</p>}
      <div className="flex gap-3"><Button type="button" variant="outline" onClick={() => setOpen(false)}>Cancel</Button><Button type="submit" full loading={send.isPending} disabled={!to.trim()}>Give ticket</Button></div>
    </form>
  );
}

/** Notes from the host: parking, a new start time, what to bring. */
function Updates({ b }: { b: BookingDetail }) {
  const q = useQuery({ queryKey: ["announcements", b.party_id], queryFn: () => api<AnnouncementOut[]>(`/parties/${b.party_id}/announcements`), retry: false });
  if (!q.data || q.data.length === 0) return null;
  return (
    <Card className="space-y-2">
      <p className="flex items-center gap-2 font-medium"><Megaphone aria-hidden className="size-5" />From the host</p>
      <ul className="space-y-2 text-sm">{q.data.slice(0, 3).map((a) => <li key={a.id}><span className="text-muted">{new Date(a.created_at).toLocaleString()}</span><br />{a.text}</li>)}</ul>
    </Card>
  );
}

export function TicketExtras({ b }: { b: BookingDetail }) {
  const live = b.status === "confirmed" || b.status === "pending_payment" || b.status === "requested";
  return (
    <>
      {(b.status === "confirmed" || b.status === "checked_in" || b.status === "pending_payment") && <Updates b={b} />}
      {live && <Names b={b} />}
      {b.transferred && b.status === "confirmed" && <Card><p className="text-sm text-muted">This ticket was given to you. It cannot be cancelled for a refund.</p></Card>}
      <Transfer b={b} />
      <Link to={`/help/new?booking=${b.id}`} className="inline-flex min-h-11 items-center gap-2 text-sm underline"><LifeBuoy aria-hidden className="size-4" />Need help with this booking?</Link>
      {b.total_paise > 0 && b.status !== "requested" && <Link to={`/tickets/${b.id}/receipt`} className="inline-flex min-h-11 items-center gap-2 text-sm underline"><Receipt aria-hidden className="size-4" />Receipt and refund status</Link>}
    </>
  );
}
