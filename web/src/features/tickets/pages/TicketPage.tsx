import { RateHostCard } from "../../reviews/components/RateHostCard";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Button } from "../../../components/ui/Button";
import { Card } from "../../../components/ui/Card";
import { Chip } from "../../../components/ui/Chip";
import { Skeleton } from "../../../components/ui/Skeleton";
import { api, ApiError } from "../../../lib/api";
import { formatDateTime } from "../../../lib/datetime";
import { formatPrice } from "../../../lib/money";
import type { BookingDetail } from "../../../lib/types";
import { clock, useCountdown } from "../../booking/components/useCountdown";
import { ReportSheet } from "../../reviews/components/ReportSheet";
import { QrCode } from "../components/QrCode";

function Cancel({ b }: { b: BookingDetail }) {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const cancel = useMutation({
    mutationFn: () => api<BookingDetail>(`/me/bookings/${b.id}/cancel`, { method: "POST" }),
    onSuccess: (out) => { qc.setQueryData(["booking", b.id], out); void qc.invalidateQueries({ queryKey: ["my-bookings"] }); },
    onError: (e) => setError(e instanceof ApiError ? e.message : "Something went wrong. Try again."),
  });
  if (!b.can_cancel) return null;
  if (!open) return <Button variant="outline" full onClick={() => setOpen(true)}>{b.status === "requested" ? "Withdraw request" : "Cancel booking"}</Button>;
  const r = b.refund_preview;
  return (
    <div className="space-y-3 rounded-2xl border border-danger p-4">
      <p className="font-medium text-danger">{b.status === "confirmed" ? "Cancel your booking?" : "Are you sure?"}</p>
      {r && (
        <p className="text-sm">
          You would get back <strong>{r.total_paise === 0 ? "₹0" : formatPrice(r.total_paise)}</strong> ({r.percent}% of your tickets). The platform fee is not refunded when you cancel.
        </p>
      )}
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      <div className="flex gap-3">
        <Button variant="outline" onClick={() => setOpen(false)}>Keep it</Button>
        <Button full loading={cancel.isPending} onClick={() => cancel.mutate()}>Yes, cancel</Button>
      </div>
    </div>
  );
}

export function TicketPage() {
  const { id = "" } = useParams();
  const q = useQuery({ queryKey: ["booking", id], queryFn: () => api<BookingDetail>(`/me/bookings/${id}`), retry: false });
  const b = q.data;
  const left = useCountdown(b?.seconds_left, q.dataUpdatedAt);

  if (q.isPending) return <Skeleton className="mt-6 h-72" />;
  if (!b) return <p className="py-16 text-center text-muted">Ticket not found.</p>; // a failed refresh keeps the last data on screen
  const confirmed = b.status === "confirmed" || b.status === "checked_in";

  return (
    <section className="space-y-4 py-2">
      <Link to="/tickets" className="text-sm text-muted underline">← My tickets</Link>
      <div className="space-y-1">
        <h1 className="text-3xl leading-tight">{b.party_title}</h1>
        <p className="text-muted">{formatDateTime(b.start_at)}{b.area_label ? ` · ${b.area_label}` : ""}</p>
        <p className="text-sm text-muted">{b.quantity} × {b.tier_name} · hosted by {b.host_first_name}</p>
        <Chip>{b.status.replace(/_/g, " ")}</Chip>
      </div>

      {confirmed && b.ticket_token && (
        <Card className="space-y-3 text-center">
          <QrCode text={b.ticket_token} />
          <p className="text-sm text-muted">{b.status === "checked_in" ? "You are checked in. Enjoy the party!" : "Show this to the host at the door."}</p>
        </Card>
      )}

      {confirmed && b.address && (
        <Card className="space-y-1">
          <p className="text-sm text-muted">Address</p>
          <p className="font-medium">{b.address.full_address}</p>
          {b.address.address_notes && <p className="text-sm">{b.address.address_notes}</p>}
        </Card>
      )}

      {b.status === "pending_payment" && (
        <Card className="space-y-3">
          <p>Your seats are held for <strong>{left == null ? "" : clock(left)}</strong>. Pay to confirm.</p>
          <Link to={`/p/${b.party_slug}/book?booking=${b.id}`}><Button full>Continue to payment</Button></Link>
        </Card>
      )}
      {b.can_review_host && <RateHostCard bookingId={b.id} partyId={b.party_id} hostName={b.host_first_name} hostUsername={b.host_username} />}
      {b.status === "requested" && <Card><p>The host has not decided yet. You will get an alert.</p></Card>}
      {(b.status === "expired" || b.status === "rejected" || b.status.startsWith("cancelled")) && (
        <Card className="space-y-2"><p className="text-sm text-muted">This booking is no longer active.</p><Link to={`/p/${b.party_slug}`} className="underline">See the party</Link></Card>
      )}

      <dl className="space-y-1 text-sm">
        <div className="flex justify-between"><dt className="text-muted">Tickets</dt><dd>{formatPrice(b.ticket_paise)}</dd></div>
        <div className="flex justify-between"><dt className="text-muted">Platform fee</dt><dd>{formatPrice(b.fee_paise)}</dd></div>
        <div className="flex justify-between font-medium"><dt>Total</dt><dd>{formatPrice(b.total_paise)}</dd></div>
      </dl>

      <Cancel b={b} />
      {confirmed && <ReportSheet partyId={b.party_id} label="Report a problem with this party" />}
    </section>
  );
}
