import { useQuery } from "@tanstack/react-query";
import { useEffect } from "react";
import { ArrowLeft, BadgeCheck, CalendarDays, Cake, Check, ChevronRight, Clock, Lock, MapPin, MessageCircle, RotateCcw, Share2, Shirt, ShieldCheck, Star, Ticket, Users, Utensils, Wine, Zap, type LucideIcon } from "lucide-react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useAuth } from "../../../app/auth";
import { Avatar } from "../../../components/ui/Avatar";
import { Button } from "../../../components/ui/Button";
import { ReviewList } from "../../reviews/components/ReviewList";
import type { Key } from "../../../i18n/en";
import { useI18n, useT } from "../../../i18n";
import { SaveButton } from "../../saved/components/SaveButton";
import { Attendees } from "../components/Attendees";
import { FriendsGoing } from "../components/FriendsGoing";
import { Waitlist } from "../components/Waitlist";
import { MemoriesSection } from "../components/MemoriesSection";
import { Chip } from "../../../components/ui/Chip";
import { Skeleton } from "../../../components/ui/Skeleton";
import { SwipeToJoin } from "../../../components/ui/SwipeToJoin";
import { api } from "../../../lib/api";
import { dateBadge, dayLabel, formatTime } from "../../../lib/datetime";
import { formatPrice } from "../../../lib/money";
import type { PartyPublic } from "../../../lib/types";
import { OfferBanner, TierPrice } from "../../offers/components/OfferBanner";
import { alcoholText, bookLabel, bookState, policyText, seatsText } from "../../feed/format";
import { SuperhostBadge } from "../../../components/ui/SuperhostBadge";

const API_URL = import.meta.env.VITE_API_URL ?? "";

export function PartyPage() {
  const { slug = "" } = useParams();
  const { user } = useAuth();
  const t = useT();
  const { lang } = useI18n();
  const navigate = useNavigate();
  // Count one view per visit (not per refresh of the seats): a tab opened on a party is one view.
  useEffect(() => {
    const key = `pp.viewed.${slug}`;
    try {
      if (sessionStorage.getItem(key)) return;
      sessionStorage.setItem(key, "1");
    } catch {
      /* storage blocked: count it anyway */
    }
    void api(`/parties/${encodeURIComponent(slug)}/view`, { method: "POST" }).catch(() => undefined);
  }, [slug]);
  const { data: p, isPending, isError } = useQuery({
    queryKey: ["party", slug],
    queryFn: () => api<PartyPublic>(`/parties/${encodeURIComponent(slug)}`),
    retry: false,
    refetchInterval: 5000, // seats-left stays current; TanStack pauses this while the tab is hidden
  });

  if (isPending) return <div className="-mx-4 space-y-4 md:mx-0"><Skeleton className="aspect-[4/5] w-full !rounded-none sm:aspect-[16/10]" /><div className="space-y-4 px-5"><Skeleton className="h-10 w-2/3" /><Skeleton className="h-24" /></div></div>;
  if (isError && !p) return <p className="py-16 text-center text-muted">This party could not be found.</p>;

  const book = bookState(p);
  const cheapest = Math.min(...p.tiers.filter((t) => t.on_sale).map((t) => t.price_paise), Infinity);
  const policy = policyText(t, p.cancellation_policy);
  const day = dateBadge(p.start_at, lang === "hi" ? "hi-IN" : "en-IN");

  const share = async () => {
    const url = window.location.href;
    try {
      if (navigator.share) await navigator.share({ title: p.title, url });
      else await navigator.clipboard.writeText(url);
    } catch {
      /* the person closed the share sheet: nothing to do */
    }
  };

  // `swipe`: the phone bar uses the swipe-to-join slider (a tap still works); the side card keeps the plain button.
  const action = (swipe: boolean) => (
    <>
      <div className="min-w-0">
        <p className="text-xs text-muted">{cheapest === Infinity || cheapest === 0 ? seatsText(t, p.seats_left, p.capacity) : `${t("party.from")} · ${seatsText(t, p.seats_left, p.capacity)}`}</p>
        <p className="font-serif text-2xl leading-tight">{cheapest === Infinity ? "—" : formatPrice(cheapest)}{cheapest > 0 && cheapest !== Infinity && <span className="ml-1 font-sans text-xs text-muted">{t("party.plusFee")}</span>}</p>
      </div>
      {book.kind === "waitlist" ? (
        <Waitlist party={p} />
      ) : book.enabled && swipe && book.kind === "book" ? (
        <SwipeToJoin label={t("party.swipe")} onDone={() => navigate(`/p/${p.slug}/book`)} className="min-w-44 flex-1" />
      ) : book.enabled ? (
        <Link to={`/p/${p.slug}/book`} className="inline-flex h-12 min-w-40 items-center justify-center rounded-2xl bg-accent px-6 text-[15px] font-medium text-on-accent shadow-soft transition duration-150 hover:opacity-90 active:scale-[0.98]">{bookLabel(t, book.label)}</Link>
      ) : (
        <Button disabled className="min-w-40">{bookLabel(t, book.label)}</Button>
      )}
    </>
  );

  const facts: [LucideIcon, string, string][] = [
    [Cake, t("party.age"), `${p.min_age}+`],
    [Wine, t("party.drinks"), alcoholText(t, p.alcohol_policy)],
    [Utensils, t("party.food"), p.food === "none" ? t("party.notProvided") : t(`food.${p.food}` as Key)],
    [Zap, t("party.booking"), p.booking_mode === "instant" ? t("party.instant") : t("party.approves")],
  ];
  if (p.dress_code) facts.push([Shirt, t("party.dress"), p.dress_code]);

  return (
    <article className="-mx-4 pb-28 md:mx-0 md:pb-10">
      <div className="relative">
        {p.photos.length > 0 ? (
          <ul tabIndex={0} aria-label={t("card.photos")} className="flex snap-x snap-mandatory overflow-x-auto [scrollbar-width:none] md:gap-2 md:rounded-[32px]">
            {p.photos.map((src, i) => (
              <li key={src} className="w-full shrink-0 snap-center">
                <img src={`${API_URL}${src}`} alt={i === 0 ? p.title : ""} className="aspect-[4/5] w-full object-cover sm:aspect-[16/10] md:max-h-[520px]" />
              </li>
            ))}
          </ul>
        ) : (
          <div aria-hidden className="aspect-[4/5] w-full bg-border sm:aspect-[16/10] md:rounded-[32px]" />
        )}
        <div aria-hidden className="pointer-events-none absolute inset-x-0 top-0 h-28 bg-gradient-to-b from-black/45 to-transparent md:rounded-t-[32px]" />
        <Link to="/" aria-label={t("party.back")} className="absolute left-4 top-[max(1rem,env(safe-area-inset-top))] grid size-11 place-items-center rounded-full bg-white/90 text-black shadow-soft backdrop-blur transition active:scale-95">
          <ArrowLeft className="size-5" />
        </Link>
        <div className="absolute right-4 top-[max(1rem,env(safe-area-inset-top))] flex gap-2">
          <SaveButton partyId={p.id} className="!size-11" />
          <a href={`https://wa.me/?text=${encodeURIComponent(`${p.title} - coming? ${window.location.href}`)}`} target="_blank" rel="noopener noreferrer" aria-label="Share on WhatsApp" className="grid size-11 place-items-center rounded-full bg-[#25D366] text-white shadow-soft transition active:scale-95">
            <MessageCircle className="size-5" />
          </a>
          <button type="button" onClick={() => void share()} aria-label={t("party.share")} className="grid size-11 place-items-center rounded-full bg-white/90 text-black shadow-soft backdrop-blur transition active:scale-95">
            <Share2 className="size-5" />
          </button>
        </div>
        {p.photos.length > 1 && <span className="absolute bottom-10 right-4 rounded-full bg-black/60 px-3 py-1 text-xs font-medium text-white backdrop-blur md:bottom-4">{t("party.photos", { n: p.photos.length })}</span>}
      </div>

      <div className="relative -mt-7 rounded-t-[32px] bg-background px-5 pt-7 md:mt-0 md:rounded-none md:bg-transparent md:px-0 md:pt-8 lg:grid lg:grid-cols-[1fr_360px] lg:gap-12">
        <div className="space-y-8">
          <header className="space-y-3">
            <div className="flex flex-wrap gap-1.5">{p.vibe_tags.map((v) => <Chip key={v}>{v}</Chip>)}</div>
            <h1 className="text-3xl leading-[1.1] [text-wrap:balance] md:text-4xl">{p.title}</h1>
            <div className="flex flex-wrap gap-2 pt-1">
              {p.seats_left > 0 && p.seats_left <= 5 && <span className="inline-flex items-center gap-1.5 rounded-full bg-coral px-3 py-1.5 text-xs font-bold text-black"><Zap aria-hidden className="size-3.5 fill-current" />{t("party.hurry", { n: p.seats_left })}</span>}
              <span className="inline-flex items-center gap-1.5 rounded-full bg-lime px-3 py-1.5 text-xs font-semibold text-black"><ShieldCheck aria-hidden className="size-3.5" />{t("party.trust")}</span>
            </div>
          </header>

          <ul className="grid grid-cols-2 gap-3">
            {[
              [CalendarDays, `${day.dow}, ${day.day} ${day.mon}`, t("party.date")],
              [Clock, `${formatTime(p.start_at)} – ${formatTime(p.end_at)}`, t("party.time")],
              [MapPin, p.area_label ?? "Delhi", t("party.areaHint")],
              [Users, t("party.guestsMax", { n: p.capacity }), seatsText(t, p.seats_left, p.capacity)],
            ].map(([Icon, title, sub]) => {
              const I = Icon as LucideIcon;
              return (
                <li key={sub as string} className="flex items-start gap-3 rounded-2xl bg-surface p-3.5 shadow-soft ring-1 ring-border/60">
                  <span aria-hidden className="grid size-9 shrink-0 place-items-center rounded-xl bg-border/60"><I className="size-[18px]" /></span>
                  <span className="min-w-0 leading-tight">
                    <span className="block text-sm font-medium">{title as string}</span>
                    <span className="block truncate text-xs text-muted">{sub as string}</span>
                  </span>
                </li>
              );
            })}
          </ul>

          <Link to={`/u/${p.host.username}`} className="group flex items-center gap-4 rounded-3xl bg-surface p-4 shadow-soft ring-1 ring-border/60 transition hover:shadow-lift">
            <Avatar url={p.host.photo_url} name={p.host.first_name} size={56} />
            <div className="min-w-0 flex-1 leading-tight">
              <p className="text-xs text-muted">{t("party.hostedBy")}</p>
              <p className="flex items-center gap-1.5 font-serif text-xl">{p.host.first_name}{p.host.verified && <BadgeCheck aria-label={t("card.verifiedHost")} className="size-5 fill-success text-surface" />}{p.host.superhost && <SuperhostBadge />}</p>
              <p className="mt-0.5 flex items-center gap-1 text-sm text-muted">
                {p.host.rating_count > 0 ? <><Star aria-hidden className="size-3.5 fill-current" />{p.host.rating_avg.toFixed(1)} ({p.host.rating_count})</> : t("card.newHost")}
                {p.host.member_since ? ` · ${t("party.memberSince", { year: p.host.member_since })}` : ""}
              </p>
            </div>
            <ChevronRight aria-hidden className="size-5 text-muted transition group-hover:translate-x-0.5" />
          </Link>

          {user?.username !== p.host.username && (
            <Link to={user ? `/messages/p/${p.slug}` : `/login?next=${encodeURIComponent(`/messages/p/${p.slug}`)}`} className="flex items-center justify-center gap-2 rounded-2xl border border-border-strong/40 bg-surface py-3 text-sm font-medium shadow-soft transition active:scale-[0.99]">
              <MessageCircle aria-hidden className="size-4" />{t("party.ask", { name: p.host.first_name })}
            </Link>
          )}

          {p.description && (
            <section className="space-y-2">
              <h2 className="text-2xl">{t("party.about")}</h2>
              <p className="whitespace-pre-line text-[17px] leading-relaxed text-text/90">{p.description}</p>
            </section>
          )}

          {p.host.rating_count > 0 && (
            <section className="space-y-3">
              <div className="flex items-end justify-between gap-3">
                <h2 className="text-2xl">{t("party.guestsSay")}</h2>
                <Link to={`/u/${p.host.username}`} className="text-sm text-muted underline">{t("party.allReviews")}</Link>
              </div>
              <ReviewList username={p.host.username} pageSize={3} more={false} />
            </section>
          )}

          <FriendsGoing partyId={p.id} />
          <Attendees partyId={p.id} />
          {p.status === "completed" && <MemoriesSection partyId={p.id} />}

          <OfferBanner partyId={p.id} />

          <section className="space-y-3">
            <h2 className="text-2xl">{t("party.tickets")}</h2>
            <ul className="space-y-2.5">
              {p.tiers.map((tier) => (
                <li key={tier.id} className="flex items-center justify-between rounded-2xl bg-surface p-4 shadow-soft ring-1 ring-border/60">
                  <div className="flex items-center gap-3">
                    <Ticket aria-hidden className="size-5 text-muted" />
                    <div className="leading-tight">
                      <p className="font-medium">{tier.name}</p>
                      <p className="text-sm text-muted">{!tier.on_sale ? t("party.saleEnded") : tier.seats_left === 0 ? t("seats.soldOut") : t("party.left", { n: tier.seats_left })}{tier.on_sale && tier.sale_ends_at ? ` · ${t("party.until", { when: dayLabel(tier.sale_ends_at) + ", " + formatTime(tier.sale_ends_at) })}` : ""}</p>
                    </div>
                  </div>
                  <TierPrice partyId={p.id} tierId={tier.id} price={tier.price_paise} />
                </li>
              ))}
            </ul>
          </section>

          <section className="space-y-3">
            <h2 className="text-2xl">{t("party.good")}</h2>
            <ul className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              {facts.map(([Icon, label, value]) => (
                <li key={label} className="rounded-2xl bg-surface p-3.5 shadow-soft ring-1 ring-border/60">
                  <Icon aria-hidden className="size-5 text-muted" />
                  <p className="mt-2 text-xs text-muted">{label}</p>
                  <p className="text-sm font-medium">{value}</p>
                </li>
              ))}
            </ul>
          </section>

          {p.rules.length > 0 && (
            <section className="space-y-3">
              <h2 className="text-2xl">{t("party.rules")}</h2>
              <ul className="space-y-2">{p.rules.map((r) => <li key={r} className="flex items-start gap-3"><Check aria-hidden className="mt-0.5 size-5 shrink-0 text-success" /><span>{r}</span></li>)}</ul>
            </section>
          )}

          <section className="space-y-3">
            <h2 className="text-2xl">{t("party.cancellation", { name: policy.name })}</h2>
            <ul className="space-y-2 text-sm">{policy.lines.map((l) => <li key={l} className="flex items-start gap-3"><RotateCcw aria-hidden className="mt-0.5 size-4 shrink-0 text-muted" /><span>{l}</span></li>)}</ul>
            <p className="text-sm text-muted">{t("party.feeNote")}</p>
          </section>

          <p className="flex items-start gap-3 rounded-2xl bg-border/40 p-4 text-sm text-muted"><Lock aria-hidden className="mt-0.5 size-4 shrink-0" />{t("party.addressNote")}</p>
        </div>

        <aside className="hidden lg:block">
          <div className="sticky top-24 space-y-4 rounded-3xl bg-surface p-6 shadow-lift ring-1 ring-border/60">
            <p className="font-serif text-xl">{t("party.reserve")}</p>
            <div className="flex items-center justify-between gap-4">{action(false)}</div>
            <p className="flex items-center gap-2 text-xs text-muted"><ShieldCheck aria-hidden className="size-4 text-success" />{t("party.moneyHeld")}</p>
          </div>
        </aside>
      </div>

      {/* On phones the action floats above the tab bar. */}
      <div className="fixed inset-x-3 bottom-[calc(0.75rem+env(safe-area-inset-bottom))] z-20 flex items-center justify-between gap-4 rounded-3xl border border-border/70 bg-surface/90 px-5 py-3 shadow-lift backdrop-blur-xl lg:hidden">
        {action(true)}
      </div>
    </article>
  );
}
