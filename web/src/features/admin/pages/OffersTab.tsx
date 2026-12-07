import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "../../../components/ui/Button";
import { FilterChip } from "../../../components/ui/FilterChip";
import { Input } from "../../../components/ui/Input";
import { api, ApiError } from "../../../lib/api";
import { formatDateTime } from "../../../lib/datetime";
import { formatPrice as price } from "../../../lib/money";
import type { PartyHit } from "../../../lib/types";
import { OfferFace } from "../../offers/components/OfferFace";
import { headlineOf, type AdminOffer, type Offer } from "../../offers/format";
import { Act, Empty, Failed, Loading, post, useAdmin } from "../kit";

type Scope = Offer["scope"];
const formatPrice = (paise: number) => (paise === 0 ? "₹0" : price(paise)); // an offer's zero is ₹0, not "Free"
const rupees = (v: string) => Math.round(Number(v) * 100);
const localInput = (d: Date) => new Date(d.getTime() - d.getTimezoneOffset() * 60_000).toISOString().slice(0, 16);
const DURATIONS: [string, number][] = [["2 hours", 2], ["6 hours", 6], ["24 hours", 24], ["3 days", 72], ["7 days", 168]];
const STATE_TONE: Record<string, string> = { live: "bg-success text-white", scheduled: "bg-warning text-on-warning", paused: "bg-border text-text", exhausted: "bg-danger text-white", expired: "bg-border text-muted", ended: "bg-border text-muted" };

function Stat({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="rounded-2xl border border-border bg-surface p-3">
      <p className="text-xs text-muted">{label}</p>
      <p className="font-serif text-2xl">{value}</p>
      {sub && <p className="text-xs text-muted">{sub}</p>}
    </div>
  );
}

function PartyPicker({ picked, onChange }: { picked: PartyHit[]; onChange: (p: PartyHit[]) => void }) {
  const [q, setQ] = useState("");
  const res = useQuery({ queryKey: ["admin", "search", q, "live"], queryFn: () => api<PartyHit[]>(`/admin/parties-search?q=${encodeURIComponent(q)}&status=live`), enabled: q.trim().length > 1 });
  const ids = new Set(picked.map((p) => p.id));
  return (
    <div className="space-y-2 sm:col-span-2">
      <Input label="Find live parties" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Title, area or host" />
      <div className="flex flex-wrap gap-2">
        {picked.map((p) => <FilterChip key={p.id} label={`${p.title} ✕`} active onClick={() => onChange(picked.filter((x) => x.id !== p.id))} />)}
        {res.data?.filter((p) => !ids.has(p.id)).slice(0, 8).map((p) => <FilterChip key={p.id} label={`+ ${p.title}`} active={false} onClick={() => onChange([...picked, p])} />)}
      </div>
    </div>
  );
}

function Create({ onDone }: { onDone: () => void }) {
  const qc = useQueryClient();
  const now = new Date();
  const [title, setTitle] = useState("");
  const [subtitle, setSubtitle] = useState("");
  const [kind, setKind] = useState<"percent" | "flat">("percent");
  const [value, setValue] = useState("20");
  const [cap, setCap] = useState("100");
  const [minTicket, setMinTicket] = useState("");
  const [startsAt, setStartsAt] = useState(localInput(now));
  const [endsAt, setEndsAt] = useState(localInput(new Date(now.getTime() + 24 * 3_600_000)));
  const [scope, setScope] = useState<Scope>("all");
  const [parties, setParties] = useState<PartyHit[]>([]);
  const [hosts, setHosts] = useState("");
  const [area, setArea] = useState("");
  const [budget, setBudget] = useState("");
  const [perUser, setPerUser] = useState("1");
  const [first, setFirst] = useState(false);
  const [flash, setFlash] = useState(true);
  const [badge, setBadge] = useState("");
  const [priority, setPriority] = useState("0");
  const [sample, setSample] = useState("500");
  const [error, setError] = useState<string | null>(null);

  const amount = kind === "flat" ? rupees(value) : Math.round(Number(value));
  const capPaise = kind === "percent" && cap ? rupees(cap) : null;
  const minPaise = minTicket ? rupees(minTicket) : 0;
  const ok = amount >= 1 && Number.isFinite(amount);
  const preview = useQuery({
    queryKey: ["admin", "offer-preview", kind, amount, capPaise, minPaise, sample],
    queryFn: () => post("/admin/offers/preview", { kind, value: amount, max_discount_paise: capPaise, min_ticket_paise: minPaise, ticket_paise: rupees(sample || "0") }) as Promise<{ applies: boolean; discount_paise: number; price_after_paise: number; capped_by_platform: boolean; platform_ceiling_paise: number }>,
    enabled: ok,
    retry: false,
  });
  const ends = new Date(endsAt);
  const face: Offer = {
    id: "preview", title: title || "Your offer title", subtitle, headline: headlineOf(kind, ok ? amount : 0, capPaise), kind, value: amount, max_discount_paise: capPaise,
    min_ticket_paise: minPaise, badge_text: badge, flash, priority: 0, starts_at: startsAt, ends_at: endsAt, seconds_left: Math.max(0, Math.round((ends.getTime() - new Date(startsAt).getTime()) / 1000)) /* as it reads at launch */,
    scope, party_ids: [], host_ids: [], host_usernames: [], area: null, first_booking_only: first,
  };

  const create = useMutation({
    mutationFn: () =>
      api<AdminOffer>("/admin/offers", {
        method: "POST",
        body: JSON.stringify({
          title: title.trim(), subtitle: subtitle.trim(), kind, value: amount, max_discount_paise: capPaise, min_ticket_paise: minPaise,
          starts_at: new Date(startsAt).toISOString(), ends_at: ends.toISOString(), scope,
          party_ids: parties.map((p) => p.id), host_usernames: hosts.split(/[\s,]+/).filter(Boolean), area: area.trim() || null,
          first_booking_only: first, per_user_limit: perUser ? Number(perUser) : null, budget_paise: budget ? rupees(budget) : null,
          flash, badge_text: badge.trim(), priority: Number(priority) || 0,
        }),
      }),
    onSuccess: () => { setError(null); void qc.invalidateQueries({ queryKey: ["admin"] }); void qc.invalidateQueries({ queryKey: ["offers"] }); onDone(); },
    onError: (e) => setError(e instanceof ApiError ? e.message : "Could not save the offer."),
  });
  const select = "mt-1 h-12 w-full rounded-xl border border-border bg-background px-3 text-base";
  const p = preview.data;

  return (
    <form className="space-y-4 rounded-2xl border border-border bg-surface p-4" onSubmit={(e) => { e.preventDefault(); create.mutate(); }}>
      <p className="text-sm text-muted">We pay for offers. Guests get them automatically, the host still earns the full price, and the budget is the most we can spend.</p>
      <div className="mx-auto max-w-[340px]" aria-label="What the guest sees"><OfferFace o={face} index={0} left={face.seconds_left} /></div>
      {p && (
        <p className={`rounded-xl px-3 py-2 text-sm ${p.applies ? "bg-success/10 text-success" : "bg-border/60 text-muted"}`} aria-live="polite">
          {p.applies ? <>A {formatPrice(rupees(sample || "0"))} booking costs <strong>{formatPrice(p.price_after_paise)}</strong> (guest saves {formatPrice(p.discount_paise)}).</> : "The sample booking does not qualify."}
          {p.capped_by_platform && ` Held to the platform ceiling of ${formatPrice(p.platform_ceiling_paise)} per booking.`}
        </p>
      )}
      <div className="grid gap-3 sm:grid-cols-2">
        <Input label="Title" value={title} onChange={(e) => setTitle(e.target.value)} maxLength={80} placeholder="Weekend flash sale" />
        <Input label="Small print line (optional)" value={subtitle} onChange={(e) => setSubtitle(e.target.value)} maxLength={120} />
        <label className="block text-sm font-medium">Type
          <select value={kind} onChange={(e) => setKind(e.target.value as "percent" | "flat")} className={select}>
            <option value="percent">Percent off</option>
            <option value="flat">Rupees off</option>
          </select>
        </label>
        <Input label={kind === "percent" ? "Percent (1-100)" : "Rupees off"} type="number" inputMode="decimal" min={1} value={value} onChange={(e) => setValue(e.target.value)} />
        {kind === "percent" && <Input label="Up to (rupees, the cap)" type="number" inputMode="decimal" min={1} value={cap} onChange={(e) => setCap(e.target.value)} />}
        <Input label="Minimum booking (rupees, optional)" type="number" inputMode="decimal" min={0} value={minTicket} onChange={(e) => setMinTicket(e.target.value)} />
        <Input label="Sample booking (rupees)" type="number" inputMode="decimal" min={0} value={sample} onChange={(e) => setSample(e.target.value)} />
        <Input label="Starts" type="datetime-local" value={startsAt} onChange={(e) => setStartsAt(e.target.value)} />
        <Input label="Ends" type="datetime-local" value={endsAt} onChange={(e) => setEndsAt(e.target.value)} />
        <div className="flex flex-wrap gap-2 sm:col-span-2" role="group" aria-label="Run for">
          {DURATIONS.map(([label, h]) => <FilterChip key={label} label={label} active={false} onClick={() => setEndsAt(localInput(new Date(new Date(startsAt).getTime() + h * 3_600_000)))} />)}
        </div>
        <label className="block text-sm font-medium">Who gets it
          <select value={scope} onChange={(e) => setScope(e.target.value as Scope)} className={select}>
            <option value="all">Every party</option>
            <option value="parties">Chosen parties</option>
            <option value="hosts">Chosen hosts</option>
            <option value="area">One area</option>
          </select>
        </label>
        {scope === "hosts" && <Input label="Host usernames (comma separated)" value={hosts} onChange={(e) => setHosts(e.target.value)} placeholder="@asha, @ben" />}
        {scope === "area" && <Input label="Area text" value={area} onChange={(e) => setArea(e.target.value)} placeholder="Hauz Khas" maxLength={80} />}
        {scope === "parties" && <PartyPicker picked={parties} onChange={setParties} />}
        <Input label="Budget (rupees, blank = no cap)" type="number" inputMode="decimal" min={1} value={budget} onChange={(e) => setBudget(e.target.value)} />
        <Input label="Uses per person (blank = unlimited)" type="number" inputMode="numeric" min={1} value={perUser} onChange={(e) => setPerUser(e.target.value)} />
        <Input label="Badge text (optional)" value={badge} onChange={(e) => setBadge(e.target.value)} maxLength={24} placeholder="FLASH" />
        <Input label="Priority (higher shows first)" type="number" inputMode="numeric" min={0} value={priority} onChange={(e) => setPriority(e.target.value)} />
        <label className="flex min-h-11 items-center gap-3 text-sm"><input type="checkbox" className="size-5 accent-primary" checked={flash} onChange={(e) => setFlash(e.target.checked)} />Flash: show a live countdown</label>
        <label className="flex min-h-11 items-center gap-3 text-sm"><input type="checkbox" className="size-5 accent-primary" checked={first} onChange={(e) => setFirst(e.target.checked)} />First booking only</label>
      </div>
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      <div className="sticky bottom-2 z-10 flex gap-2">
        <Button type="submit" full loading={create.isPending} disabled={title.trim().length < 2 || !ok}>Launch offer</Button>
        <Button type="button" variant="ghost" onClick={onDone}>Cancel</Button>
      </div>
    </form>
  );
}

function OfferRow({ o }: { o: AdminOffer }) {
  const s = o.stats;
  const pct = o.budget_paise ? Math.min(100, Math.round((s.used_paise / o.budget_paise) * 100)) : 0;
  const open = o.status !== "ended";
  const [confirm, setConfirm] = useState(false);
  return (
    <li className="space-y-3 rounded-2xl border border-border bg-surface p-4">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="font-medium">{o.title}</p>
          <p className="text-sm text-muted">{o.headline} · {formatDateTime(o.starts_at)} to {formatDateTime(o.ends_at)}</p>
          <p className="text-xs text-muted">{o.scope === "all" ? "Every party" : o.scope === "area" ? `Area: ${o.area}` : o.scope === "parties" ? `${o.party_ids.length} chosen parties` : `Hosts: ${o.host_usernames.map((h) => `@${h}`).join(", ")}`}{o.first_booking_only ? " · first booking only" : ""}{o.flash ? " · flash" : ""}</p>
        </div>
        <span className={`shrink-0 rounded-full px-2.5 py-1 text-xs font-semibold ${STATE_TONE[o.state] ?? "bg-border"}`}>{o.state}</span>
      </div>
      <div className="space-y-1">
        <div className="flex justify-between text-xs text-muted"><span>Spent {formatPrice(s.used_paise)}{o.budget_paise ? ` of ${formatPrice(o.budget_paise)}` : " (no cap)"}</span>{o.budget_paise ? <span>{pct}%</span> : null}</div>
        {o.budget_paise ? <div className="h-2 overflow-hidden rounded-full bg-border" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100} aria-label="Budget used"><div className="h-full bg-accent" style={{ width: `${pct}%` }} /></div> : null}
      </div>
      <dl className="grid grid-cols-3 gap-2 text-center text-xs">
        <div className="rounded-xl bg-background p-2"><dt className="text-muted">Redeemed</dt><dd className="text-base font-medium">{s.redemptions}</dd></div>
        <div className="rounded-xl bg-background p-2"><dt className="text-muted">Saved</dt><dd className="text-base font-medium">{formatPrice(s.savings_paise)}</dd></div>
        <div className="rounded-xl bg-background p-2"><dt className="text-muted">Gross</dt><dd className="text-base font-medium">{formatPrice(s.gross_paise)}</dd></div>
      </dl>
      {open && (
        <div className="flex flex-wrap gap-2">
          {o.status === "paused" ? <Act label="Resume" run={() => post(`/admin/offers/${o.id}/resume`)} /> : <Act label="Pause" run={() => post(`/admin/offers/${o.id}/pause`)} />}
          {!confirm ? <Button variant="outline" className="h-10 px-4 text-sm" onClick={() => setConfirm(true)}>End</Button> : (
            <>
              <Act label="Yes, end it for good" run={() => post(`/admin/offers/${o.id}/end`)} />
              <Button variant="ghost" className="h-10 px-4 text-sm" onClick={() => setConfirm(false)}>Keep it</Button>
            </>
          )}
        </div>
      )}
    </li>
  );
}

/** Offers: platform-funded discounts that apply automatically. Money, under Promo codes. */
export function OffersTab() {
  const { data, isPending, isError, refetch } = useAdmin<AdminOffer[]>("offers", "/admin/offers");
  const [making, setMaking] = useState(false);
  if (isPending) return <Loading />;
  if (isError || !data) return <Failed retry={() => void refetch()} />;
  const live = data.filter((o) => o.state === "live");
  const running = data.filter((o) => o.status !== "ended");
  const used = running.reduce((n, o) => n + o.stats.used_paise, 0);
  const budget = running.reduce((n, o) => n + (o.budget_paise ?? 0), 0);
  const all = data.reduce((n, o) => ({ saved: n.saved + o.stats.savings_paise, bookings: n.bookings + o.stats.bookings, gross: n.gross + o.stats.gross_paise }), { saved: 0, bookings: 0, gross: 0 });
  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Live now" value={String(live.length)} sub={`${data.length} in all`} />
        <Stat label="Budget spent" value={formatPrice(used)} sub={budget ? `of ${formatPrice(budget)} (capped offers)` : "no capped offers"} />
        <Stat label="Savings given" value={formatPrice(all.saved)} sub="on paid bookings" />
        <Stat label="Bookings influenced" value={String(all.bookings)} sub={`${formatPrice(all.gross)} paid`} />
      </div>
      {making ? <Create onDone={() => setMaking(false)} /> : <Button full onClick={() => setMaking(true)}>New offer</Button>}
      {data.length === 0 ? <Empty what="offers yet" /> : <ul className="space-y-3">{data.map((o) => <OfferRow key={o.id} o={o} />)}</ul>}
    </div>
  );
}
