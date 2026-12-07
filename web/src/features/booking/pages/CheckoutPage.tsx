import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { ArrowLeft, Check } from "lucide-react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Button } from "../../../components/ui/Button";
import { Card } from "../../../components/ui/Card";
import { Skeleton } from "../../../components/ui/Skeleton";
import { Textarea } from "../../../components/ui/Textarea";
import { useT } from "../../../i18n";
import { api, ApiError } from "../../../lib/api";
import { formatDateTime } from "../../../lib/datetime";
import { formatPrice } from "../../../lib/money";
import type { BookingDetail, PartyPublic, PayOut } from "../../../lib/types";
import { clock, useCountdown } from "../components/useCountdown";
import { PricePanel } from "../components/PricePanel";
import { MockPaySheet } from "../components/MockPaySheet";
import { RazorpaySheet } from "../components/RazorpaySheet";

const msg = (e: unknown) => (e instanceof ApiError ? e.message : "Something went wrong. Try again.");

/** Step 2: the seats are held. Show the price the server worked out, count down, pay. */
function PayStep({ bookingId, onRestart }: { bookingId: string; onRestart: () => void }) {
  const t = useT();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [order, setOrder] = useState<PayOut | null>(null);
  const [error, setError] = useState<string | null>(null);
  // After paying, the bank's confirmation can take a moment. Until it lands (or 60 s pass), say so
  // instead of telling a person who just paid that their hold ran out.
  const [confirming, setConfirming] = useState(false);
  useEffect(() => {
    if (!confirming) return;
    const t = setTimeout(() => setConfirming(false), 60_000);
    return () => clearTimeout(t);
  }, [confirming]);
  const q = useQuery({
    queryKey: ["booking", bookingId],
    queryFn: () => api<BookingDetail>(`/me/bookings/${bookingId}`),
    // keep checking: the webhook (not this page) is what confirms a payment
    refetchInterval: (query) => (query.state.data?.status === "pending_payment" ? 2000 : false),
  });
  const b = q.data;
  const left = useCountdown(b?.seconds_left, q.dataUpdatedAt);

  useEffect(() => {
    if (b?.status === "confirmed") navigate(`/tickets/${b.id}`, { replace: true, state: { celebrate: true } });
  }, [b?.status, b?.id, navigate]);

  const startPay = useMutation({
    mutationFn: () => api<PayOut>(`/bookings/${bookingId}/pay`, { method: "POST" }),
    onSuccess: (o) => { setError(null); setOrder(o); },
    onError: (e) => setError(msg(e)),
  });
  const release = useMutation({
    mutationFn: () => api(`/me/bookings/${bookingId}/cancel`, { method: "POST" }),
    onSuccess: () => { void qc.invalidateQueries({ queryKey: ["party"] }); onRestart(); },
    onError: (e) => setError(msg(e)),
  });

  if (q.isPending && !b) return <Skeleton className="h-48" />;
  if (!b) return <p role="alert" className="text-danger">We could not load your booking. <button className="underline" onClick={() => void q.refetch()}>Try again</button></p>;
  if (confirming && b.status === "pending_payment") {
    return (
      <Card className="space-y-2" role="status">
        <p className="font-serif text-xl">{t("checkout.confirming")}</p>
        <p className="text-sm text-muted">Please keep this page open. Your ticket appears as soon as the payment is confirmed. You will not be charged twice.</p>
      </Card>
    );
  }
  if (b.status === "expired" || (b.status === "pending_payment" && left === 0)) {
    return (
      <Card className="space-y-3">
        <p className="font-serif text-xl">{t("checkout.holdEnded")}</p>
        <p className="text-sm text-muted">The seats went back on sale. You can try again if there are any left.</p>
        <Button full onClick={onRestart}>{t("checkout.startAgain")}</Button>
      </Card>
    );
  }
  if (b.status === "requested") {
    return (
      <Card className="space-y-3">
        <p className="font-serif text-xl">Request sent</p>
        <p className="text-sm text-muted">The host will look at it. You will get an alert, and you will have 2 hours to pay once it is approved.</p>
        <Link to={`/tickets/${b.id}`}><Button full>See my request</Button></Link>
      </Card>
    );
  }
  if (b.status !== "pending_payment") {
    return <Card className="space-y-2"><p>This booking is {b.status.replace(/_/g, " ")}.</p><Link to="/tickets" className="underline">My tickets</Link></Card>;
  }

  return (
    <div className="space-y-4">
      <Card className="space-y-2">
        <p className="font-serif text-xl">{b.party_title}</p>
        <p className="text-sm text-muted">{formatDateTime(b.start_at)} · {b.quantity} × {b.tier_name}</p>
        <dl className="space-y-1 border-t border-border pt-2 text-sm">
          <div className="flex justify-between"><dt>{t("checkout.tickets")}</dt><dd>{b.offer_paise > 0 && <s className="mr-2 text-muted">{formatPrice(b.ticket_paise + b.discount_paise)}</s>}{formatPrice(b.ticket_paise + b.discount_paise - b.offer_paise)}</dd></div>
          {b.offer_paise > 0 && <div className="flex justify-between font-medium text-success"><dt>Offer applied</dt><dd>−{formatPrice(b.offer_paise)}</dd></div>}
          {b.discount_paise - b.offer_paise > 0 && <div className="flex justify-between text-success"><dt>{t("checkout.discount")}</dt><dd>−{formatPrice(b.discount_paise - b.offer_paise)}</dd></div>}
          <div className="flex justify-between"><dt>{t("checkout.fee")}</dt><dd>{formatPrice(b.fee_paise)}</dd></div>
          <div className="flex justify-between border-t border-border pt-1 text-base font-medium"><dt>{t("checkout.total")}</dt><dd>{formatPrice(b.total_paise)}</dd></div>
        </dl>
      </Card>
      <p role="timer" aria-live="off" className="text-center text-sm text-muted">{t("checkout.held")} <span className="font-medium text-text">{left == null ? "" : clock(left)}</span></p>
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      {order?.provider === "razorpay" ? (
        <RazorpaySheet order={order} onDone={() => { setConfirming(true); void q.refetch(); }} onCancel={() => setOrder(null)} />
      ) : order && !import.meta.env.DEV ? (
        <p role="alert" className="rounded-xl border border-border p-3 text-sm">Online payment is not switched on yet. Your seats stay held until the timer ends.</p>
      ) : order ? (
        <MockPaySheet orderId={order.order_id} amountPaise={order.amount_paise} onDone={() => { setConfirming(true); void q.refetch(); }} onCancel={() => setOrder(null)} />
      ) : (
        <Button full loading={startPay.isPending} onClick={() => startPay.mutate()}>{t("checkout.payNow", { amount: formatPrice(b.total_paise) })}</Button>
      )}
      <Button variant="ghost" full loading={release.isPending} onClick={() => release.mutate()}>{t("checkout.release")}</Button>
    </div>
  );
}

export function CheckoutPage() {
  const t = useT();
  const { slug = "" } = useParams();
  const navigate = useNavigate();
  const party = useQuery({ queryKey: ["party", slug], queryFn: () => api<PartyPublic>(`/parties/${encodeURIComponent(slug)}`), retry: false });
  const [tierId, setTierId] = useState<string | null>(null);
  const here = encodeURIComponent(`/p/${slug}/book`);
  const [quantity, setQuantity] = useState(1);
  const [note, setNote] = useState("");
  const [code, setCode] = useState("");
  // The booking id lives in the address (?booking=), so a reload, the Back button or the link from
  // "My tickets" returns to the same payment step instead of starting over with the clock running.
  const [params, setParams] = useSearchParams();
  const bookingId = params.get("booking");
  const setBookingId = (id: string | null) => setParams(id ? { booking: id } : {}, { replace: true });
  const [error, setError] = useState<{ message: string; code?: string; fields?: Record<string, string> } | null>(null);

  const reserve = useMutation({
    // The ticket id is passed in, not read from state: state set in the same click is not seen yet.
    mutationFn: (tier: string) => api<BookingDetail>("/bookings", { method: "POST", body: JSON.stringify({ tier_id: tier, quantity, note: note.trim() || null, promo_code: code || null }) }),
    onSuccess: (b) => {
      setError(null);
      if (b.status === "confirmed") navigate(`/tickets/${b.id}`, { replace: true, state: { celebrate: true } });
      else setBookingId(b.id);
    },
    onError: (e) => setError({ message: msg(e), code: e instanceof ApiError ? e.code : undefined, fields: e instanceof ApiError ? e.fields : undefined }),
  });

  const p = party.data;
  const open = p?.tiers.filter((t) => t.on_sale && t.seats_left > 0) ?? [];
  const chosen = open.find((t) => t.id === tierId) ?? open[0];
  const maxQty = Math.min(4, chosen?.seats_left ?? 1);

  if (party.isPending) return <Skeleton className="mt-6 h-64" />;
  if (!p) return <p className="py-16 text-center text-muted">This party could not be found.</p>;

  return (
    <section className="space-y-4 py-2">
      <Link to={`/p/${slug}`} className="inline-flex min-h-11 items-center gap-1 text-sm text-muted hover:text-text"><ArrowLeft aria-hidden className="size-4" />{t("checkout.back")}</Link>
      <ol className="flex items-center gap-2 text-xs font-medium" aria-label="Steps">
        {(["checkout.choose", "checkout.pay", "checkout.ticket"] as const).map((labelKey, i) => {
          const label = t(labelKey);
          const now = (bookingId ? 1 : 0) === i;
          const done = (bookingId ? 1 : 0) > i;
          return (
            <li key={label} className="flex flex-1 items-center gap-2">
              <span aria-current={now ? "step" : undefined} className={`grid size-6 shrink-0 place-items-center rounded-full text-[11px] ${now || done ? "bg-accent text-on-accent" : "bg-border text-muted"}`}>{done ? <Check aria-hidden className="size-3.5" /> : i + 1}</span>
              <span className={now ? "text-text" : "text-muted"}>{label}</span>
              {i < 2 && <span aria-hidden className="h-px flex-1 bg-border-strong/30" />}
            </li>
          );
        })}
      </ol>
      <div className="flex items-center gap-4 rounded-3xl bg-surface p-3 shadow-soft ring-1 ring-border/60">
        {p.photos[0] ? <img src={`${import.meta.env.VITE_API_URL ?? ""}${p.photos[0]}`} alt="" className="size-20 shrink-0 rounded-2xl object-cover" /> : <div aria-hidden className="size-20 shrink-0 rounded-2xl bg-border" />}
        <div className="min-w-0 leading-tight">
          <h1 className="font-serif text-xl [text-wrap:balance]">{p.booking_mode === "request" ? "Ask to join" : "Book"}: {p.title}</h1>
          <p className="mt-1 text-sm text-muted">{formatDateTime(p.start_at)}</p>
          <p className="truncate text-sm text-muted">{p.area_label}</p>
        </div>
      </div>

      {bookingId ? (
        <PayStep bookingId={bookingId} onRestart={() => { setBookingId(null); void party.refetch(); }} />
      ) : open.length === 0 ? (
        <Card><p>There are no seats left to book.</p><Link to={`/p/${slug}`} className="underline">Back to the party</Link></Card>
      ) : (
        <>
          <fieldset className="space-y-2">
            <legend className="mb-1 text-sm font-medium">{t("checkout.chooseTicket")}</legend>
            {open.map((t) => (
              <label key={t.id} className={`flex min-h-16 cursor-pointer items-center justify-between rounded-2xl bg-surface p-4 shadow-soft transition active:scale-[0.99] ${chosen?.id === t.id ? "ring-2 ring-primary" : "ring-1 ring-border/60 hover:ring-border-strong/50"}`}>
                <span className="flex items-center gap-3">
                  <input type="radio" name="tier" className="size-5 accent-[var(--primary)]" checked={chosen?.id === t.id} onChange={() => { setTierId(t.id); setQuantity(1); }} />
                  <span><span className="block font-medium">{t.name}</span><span className="text-sm text-muted">{t.seats_left} left</span></span>
                </span>
                <span className="font-medium">{formatPrice(t.price_paise)}</span>
              </label>
            ))}
          </fieldset>

          <div className="flex items-center justify-between rounded-2xl bg-surface p-4 shadow-soft ring-1 ring-border/60">
            <span className="font-medium">{t("checkout.howMany")}</span>
            <span className="flex items-center gap-3">
              <button type="button" aria-label="One fewer" disabled={quantity <= 1} onClick={() => setQuantity(quantity - 1)} className="grid size-11 place-items-center rounded-full border border-border-strong/40 bg-background text-xl transition active:scale-90 disabled:opacity-30">−</button>
              <span aria-live="polite" className="w-8 text-center font-serif text-2xl">{quantity}</span>
              <button type="button" aria-label="One more" disabled={quantity >= maxQty} onClick={() => setQuantity(quantity + 1)} className="grid size-11 place-items-center rounded-full border border-border-strong/40 bg-background text-xl transition active:scale-90 disabled:opacity-30">+</button>
            </span>
          </div>

          {chosen && chosen.price_paise > 0 && <PricePanel tierId={chosen.id} quantity={quantity} code={code} onCode={setCode} />}
          {p.booking_mode === "request" && <Textarea label={t("checkout.note")} rows={3} maxLength={300} hint="Say hello and why you would like to come." value={note} onChange={(e) => setNote(e.target.value)} />}
          <p className="text-sm text-muted">{p.booking_mode === "request" ? t("checkout.requestNote") : t("checkout.hold")}</p>
          <p className="text-sm text-muted">Before your seat is booked you will read and sign a short consent and waiver for this party.</p>
          {error && (
            <div role="alert" className="space-y-1 rounded-xl border border-danger p-3 text-sm text-danger">
              <p>{error.message}</p>
              {error.fields && error.code !== "consent_required" && Object.values(error.fields).map((m) => <p key={m}>{m}</p>)}
              {["not_verified", "underage"].includes(error.code ?? "") && <Link to={`/verify?next=${here}`} className="inline-block min-h-11 py-3 underline">{t("checkout.verify")}</Link>}
            </div>
          )}
          <Button full disabled={!chosen} loading={reserve.isPending} onClick={() => { if (chosen) reserve.mutate(chosen.id); }}>
            {p.booking_mode === "request" ? t("checkout.sendRequest") : chosen?.price_paise === 0 ? t("checkout.freeTicket") : t("checkout.reserve")}
          </Button>
        </>
      )}
    </section>
  );
}
