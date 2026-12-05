import { RateHostCard } from "../../reviews/components/RateHostCard";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, BadgeCheck, CalendarPlus, MapPin, Navigation } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import { Button } from "../../../components/ui/Button";
import { Card } from "../../../components/ui/Card";
import { Chip } from "../../../components/ui/Chip";
import { Skeleton } from "../../../components/ui/Skeleton";
import type { Key } from "../../../i18n/en";
import { useT } from "../../../i18n";
import { api, ApiError } from "../../../lib/api";
import { downloadIcs, icsFor, mapsLink } from "../../../lib/calendar";
import { dateBadge, formatDateTime, formatTime } from "../../../lib/datetime";
import { fireConfetti } from "../../../lib/confetti";
import { haptic } from "../../../lib/haptics";
import { formatPrice } from "../../../lib/money";
import type { BookingDetail } from "../../../lib/types";
import { clock, useCountdown } from "../../booking/components/useCountdown";
import { ReportSheet } from "../../reviews/components/ReportSheet";
import { QrCode } from "../components/QrCode";
import { TicketExtras } from "../components/TicketExtras";
import { MemoriesSection } from "../../party/components/MemoriesSection";

const API_URL = import.meta.env.VITE_API_URL ?? "";

function Cancel({ b }: { b: BookingDetail }) {
  const t = useT();
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const cancel = useMutation({
    mutationFn: () => api<BookingDetail>(`/me/bookings/${b.id}/cancel`, { method: "POST" }),
    onSuccess: (out) => { qc.setQueryData(["booking", b.id], out); void qc.invalidateQueries({ queryKey: ["my-bookings"] }); },
    onError: (e) => setError(e instanceof ApiError ? e.message : "Something went wrong. Try again."),
  });
  if (!b.can_cancel) return null;
  if (!open) return <Button variant="outline" full onClick={() => setOpen(true)}>{b.status === "requested" ? "Withdraw request" : t("tickets.cancel")}</Button>;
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
  const t = useT();
  const { id = "" } = useParams();
  const q = useQuery({ queryKey: ["booking", id], queryFn: () => api<BookingDetail>(`/me/bookings/${id}`), retry: false });
  const b = q.data;
  const left = useCountdown(b?.seconds_left, q.dataUpdatedAt);

  // Just booked: celebrate once. The flag is removed so a refresh does not repeat it.
  const location = useLocation();
  const navigate = useNavigate();
  const celebrated = useRef(false);
  const celebrate = (location.state as { celebrate?: boolean } | null)?.celebrate === true;
  const isConfirmed = b?.status === "confirmed";
  useEffect(() => {
    if (!celebrate || !isConfirmed || celebrated.current) return;
    celebrated.current = true;
    fireConfetti();
    haptic([30, 50, 30]);
    navigate(location.pathname, { replace: true, state: null });
  }, [celebrate, isConfirmed, navigate, location.pathname]);

  if (q.isPending) return <Skeleton className="mt-6 h-72" />;
  if (!b) return <p className="py-16 text-center text-muted">Ticket not found.</p>; // a failed refresh keeps the last data on screen
  const confirmed = b.status === "confirmed" || b.status === "checked_in";

  const when = dateBadge(b.start_at);

  return (
    <section className="mx-auto max-w-xl space-y-5 py-2">
      <Link to="/tickets" className="inline-flex min-h-11 items-center gap-1 text-sm text-muted hover:text-text"><ArrowLeft aria-hidden className="size-4" />{t("tickets.back")}</Link>

      {confirmed && b.ticket_token ? (
        <div className="animate-fade-up overflow-hidden rounded-[32px] bg-surface shadow-lift ring-1 ring-border/60">
          <div className="ticket-shine relative h-44 bg-border">
            {b.cover_url && <img src={`${API_URL}${b.cover_url}`} alt="" className="absolute inset-0 size-full object-cover" />}
            <div aria-hidden className="absolute inset-0 bg-gradient-to-t from-black/85 via-black/30 to-black/10" />
            <span className="absolute right-4 top-4 inline-flex items-center gap-1.5 rounded-full bg-white/90 px-3 py-1.5 text-xs font-semibold text-black backdrop-blur">
              <BadgeCheck aria-hidden className="size-4 fill-success text-white" />{t(`status.${b.status}` as Key)}
            </span>
            <div className="absolute inset-x-0 bottom-0 p-5 text-white">
              <h1 className="font-serif text-3xl leading-tight [text-wrap:balance]">{b.party_title}</h1>
              <p className="mt-1 text-sm text-white/85">Hosted by {b.host_first_name}</p>
            </div>
          </div>

          <div className="space-y-3 px-6 pb-6 pt-7 text-center">
            <QrCode text={b.ticket_token} />
            <p className="text-sm text-muted">{b.status === "checked_in" ? t("tickets.checkedIn") : t("tickets.qr")}</p>
          </div>

          <div className="relative" aria-hidden>
            <div className="absolute -left-4 -top-4 size-8 rounded-full bg-background shadow-[inset_-2px_0_4px_rgb(var(--shadow-rgb)/0.06)]" />
            <div className="absolute -right-4 -top-4 size-8 rounded-full bg-background shadow-[inset_2px_0_4px_rgb(var(--shadow-rgb)/0.06)]" />
            <div className="mx-6 border-t-2 border-dashed border-border-strong/30" />
          </div>

          <dl className="ticket-shine relative grid grid-cols-3 gap-2 p-6 text-center">
            <div><dt className="text-[11px] font-semibold uppercase tracking-wider text-muted">{t("party.date")}</dt><dd className="mt-1 font-serif text-lg leading-tight">{when.dow}, {when.day} {when.mon}</dd></div>
            <div><dt className="text-[11px] font-semibold uppercase tracking-wider text-muted">{t("tickets.doors")}</dt><dd className="mt-1 font-serif text-lg leading-tight">{formatTime(b.start_at)}</dd></div>
            <div><dt className="text-[11px] font-semibold uppercase tracking-wider text-muted">{t("tickets.seats")}</dt><dd className="mt-1 font-serif text-lg leading-tight">{b.quantity} × {b.tier_name}</dd></div>
          </dl>
        </div>
      ) : (
        <div className="space-y-2">
          <h1 className="text-3xl leading-tight [text-wrap:balance] md:text-4xl">{b.party_title}</h1>
          <p className="text-muted">{formatDateTime(b.start_at)}{b.area_label ? ` · ${b.area_label}` : ""}</p>
          <p className="text-sm text-muted">{b.quantity} × {b.tier_name} · hosted by {b.host_first_name}</p>
          <Chip>{b.status.replace(/_/g, " ")}</Chip>
        </div>
      )}

      {confirmed && b.address && (
        <Card className="space-y-3">
          <div className="flex items-start gap-3">
            <span aria-hidden className="grid size-10 shrink-0 place-items-center rounded-xl bg-border/60"><MapPin className="size-5" /></span>
            <div className="min-w-0">
              <p className="text-xs font-medium uppercase tracking-wider text-muted">{t("tickets.address")}</p>
              <p className="font-medium">{b.address.full_address}</p>
              {b.address.address_notes && <p className="mt-1 text-sm text-muted">{b.address.address_notes}</p>}
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <a href={mapsLink(b.address.full_address)} target="_blank" rel="noopener noreferrer" className="inline-flex h-11 items-center justify-center gap-2 rounded-2xl border border-border-strong/40 bg-background text-sm font-medium transition active:scale-[0.98]"><Navigation aria-hidden className="size-4" />{t("tickets.maps")}</a>
            <button type="button" onClick={() => downloadIcs(b.party_title, icsFor({ id: b.id, title: b.party_title, start: b.start_at!, end: b.end_at ?? b.start_at!, where: b.address!.full_address, note: b.address!.address_notes }))} className="inline-flex h-11 items-center justify-center gap-2 rounded-2xl border border-border-strong/40 bg-background text-sm font-medium transition active:scale-[0.98]"><CalendarPlus aria-hidden className="size-4" />{t("tickets.calendar")}</button>
          </div>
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

      <Card>
        <dl className="space-y-2 text-sm">
          <div className="flex justify-between"><dt className="text-muted">{t("checkout.tickets")}</dt><dd>{formatPrice(b.ticket_paise + b.discount_paise)}</dd></div>
          {b.discount_paise > 0 && <div className="flex justify-between text-success"><dt>{t("checkout.discount")}</dt><dd>−{formatPrice(b.discount_paise)}</dd></div>}
          <div className="flex justify-between"><dt className="text-muted">{t("checkout.fee")}</dt><dd>{formatPrice(b.fee_paise)}</dd></div>
          <div className="flex justify-between border-t border-border pt-2 text-base font-medium"><dt>{t("checkout.total")}</dt><dd className="font-serif text-xl">{formatPrice(b.total_paise)}</dd></div>
        </dl>
      </Card>

      <TicketExtras b={b} />
      {(b.status === "checked_in" || b.status === "completed") && <MemoriesSection partyId={b.party_id} canPost />}
      <Cancel b={b} />
      {confirmed && <ReportSheet partyId={b.party_id} label={t("tickets.report")} />}
    </section>
  );
}
