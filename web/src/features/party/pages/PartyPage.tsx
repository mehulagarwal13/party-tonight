import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { Avatar } from "../../../components/ui/Avatar";
import { Button } from "../../../components/ui/Button";
import { Attendees } from "../components/Attendees";
import { Waitlist } from "../components/Waitlist";
import { Card } from "../../../components/ui/Card";
import { Chip } from "../../../components/ui/Chip";
import { Skeleton } from "../../../components/ui/Skeleton";
import { api } from "../../../lib/api";
import { formatDateTime } from "../../../lib/datetime";
import { formatPrice } from "../../../lib/money";
import type { PartyPublic } from "../../../lib/types";
import { ALCOHOL_TEXT, bookState, POLICY_TEXT, seatsInfo } from "../../feed/format";

const API_URL = import.meta.env.VITE_API_URL ?? "";
const time = (iso: string) => new Date(iso).toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" });

export function PartyPage() {
  const { slug = "" } = useParams();
  const { data: p, isPending, isError } = useQuery({
    queryKey: ["party", slug],
    queryFn: () => api<PartyPublic>(`/parties/${encodeURIComponent(slug)}`),
    retry: false,
    refetchInterval: 5000, // seats-left stays current; TanStack pauses this while the tab is hidden
  });

  if (isPending) return <div className="space-y-4"><Skeleton className="aspect-[4/3] w-full" /><Skeleton className="h-8 w-2/3" /><Skeleton className="h-24" /></div>;
  if (isError && !p) return <p className="py-16 text-center text-muted">This party could not be found.</p>;

  const seats = seatsInfo(p.seats_left, p.capacity);
  const book = bookState(p);
  const cheapest = Math.min(...p.tiers.filter((t) => t.on_sale).map((t) => t.price_paise), Infinity);
  const policy = POLICY_TEXT[p.cancellation_policy];

  return (
    <article className="-mx-4 pb-44 md:mx-0">
      {p.photos.length > 0 ? (
        <ul className="flex snap-x snap-mandatory gap-2 overflow-x-auto md:rounded-2xl">
          {p.photos.map((src, i) => (
            <li key={src} className="w-full shrink-0 snap-center">
              <img src={`${API_URL}${src}`} alt={i === 0 ? p.title : ""} className="aspect-[4/3] w-full object-cover" />
            </li>
          ))}
        </ul>
      ) : (
        <div aria-hidden className="aspect-[4/3] w-full bg-border" />
      )}

      <div className="space-y-6 px-4 pt-5">
        <header className="space-y-2">
          <div className="flex flex-wrap gap-1.5">{p.vibe_tags.map((v) => <Chip key={v}>{v}</Chip>)}</div>
          <h1 className="text-3xl leading-tight">{p.title}</h1>
          <p className="text-muted">{formatDateTime(p.start_at)} – {time(p.end_at)}</p>
          {p.area_label && <p className="text-muted">{p.area_label}</p>}
        </header>

        <Link to={`/u/${p.host.username}`} className="flex items-center gap-3">
          <Avatar url={p.host.photo_url} name={p.host.first_name} size={48} />
          <div>
            <p className="font-medium">Hosted by {p.host.first_name}{p.host.verified && <span className="ml-2 rounded-full bg-success/15 px-2 py-0.5 text-xs font-medium text-success">✓ Verified</span>}</p>
            <p className="text-sm text-muted">{p.host.rating_count > 0 ? `★ ${p.host.rating_avg.toFixed(1)} (${p.host.rating_count})` : "New host"}{p.host.member_since ? ` · Member since ${p.host.member_since}` : ""}</p>
          </div>
        </Link>

        {p.description && <p className="whitespace-pre-line">{p.description}</p>}

        <Attendees partyId={p.id} />

        <section className="space-y-2">
          <h2 className="text-xl">Tickets</h2>
          <ul className="space-y-2">
            {p.tiers.map((t) => (
              <li key={t.id}>
                <Card className="flex items-center justify-between !p-3">
                  <div>
                    <p className="font-medium">{t.name}</p>
                    <p className="text-sm text-muted">{!t.on_sale ? "Sale ended" : t.seats_left === 0 ? "Sold out" : `${t.seats_left} left`}</p>
                  </div>
                  <p className="font-medium">{formatPrice(t.price_paise)}</p>
                </Card>
              </li>
            ))}
          </ul>
          <p className={`text-sm ${seats.tone === "few" ? "text-warning" : seats.tone === "none" ? "text-danger" : "text-muted"}`}>{seats.text}</p>
        </section>

        <section className="space-y-2">
          <h2 className="text-xl">Good to know</h2>
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-sm">
            <dt className="text-muted">Age</dt><dd>{p.min_age}+</dd>
            <dt className="text-muted">Alcohol</dt><dd>{ALCOHOL_TEXT[p.alcohol_policy]}</dd>
            <dt className="text-muted">Food</dt><dd className="capitalize">{p.food === "none" ? "Not provided" : p.food}</dd>
            {p.dress_code && <><dt className="text-muted">Dress code</dt><dd>{p.dress_code}</dd></>}
            <dt className="text-muted">Booking</dt><dd>{p.booking_mode === "instant" ? "Instant" : "Host approves each guest"}</dd>
          </dl>
        </section>

        {p.rules.length > 0 && (
          <section className="space-y-2">
            <h2 className="text-xl">House rules</h2>
            <ul className="list-disc space-y-1 pl-5 text-sm">{p.rules.map((r) => <li key={r}>{r}</li>)}</ul>
          </section>
        )}

        <section className="space-y-2">
          <h2 className="text-xl">Cancellation: {policy.name}</h2>
          <ul className="list-disc space-y-1 pl-5 text-sm">{policy.lines.map((l) => <li key={l}>{l}</li>)}</ul>
          <p className="text-sm text-muted">The platform fee is not refunded if you cancel. If the host cancels, you get everything back.</p>
        </section>

        <p className="rounded-xl border border-border p-3 text-sm text-muted">The exact address is shared with you after your booking is confirmed.</p>
      </div>

      {/* Sits just above the bottom tab bar on phones. */}
      <div className="fixed inset-x-0 bottom-[calc(3rem+env(safe-area-inset-bottom))] z-10 flex items-center justify-between gap-4 border-t border-border bg-surface px-4 py-3 md:bottom-0">
        <div>
          <p className="text-xs text-muted">{cheapest === Infinity ? "" : cheapest === 0 ? "" : "From (plus a small service fee)"}</p>
          <p className="text-lg font-medium">{cheapest === Infinity ? "—" : formatPrice(cheapest)}</p>
        </div>
        {book.kind === "waitlist" ? (
          <Waitlist party={p} />
        ) : book.enabled ? (
          <Link to={`/p/${p.slug}/book`} className="inline-flex h-12 min-w-44 items-center justify-center rounded-xl bg-primary px-5 text-base font-medium text-on-primary">{book.label}</Link>
        ) : (
          <Button disabled className="min-w-44">{book.label}</Button>
        )}
      </div>
    </article>
  );
}
