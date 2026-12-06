import { useQuery } from "@tanstack/react-query";
import { Heart, Star } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { Skeleton } from "../../../components/ui/Skeleton";
import { useT } from "../../../i18n";
import { api } from "../../../lib/api";
import { dateBadge } from "../../../lib/datetime";
import { formatPrice } from "../../../lib/money";
import type { BlockedPerson, BookingOut, FeedItem, FeedPage } from "../../../lib/types";
import { cardPhotos } from "../../feed/format";

const API_URL = import.meta.env.VITE_API_URL ?? "";

function Rail({ title, to, children }: { title: string; to?: string; children: ReactNode }) {
  const t = useT();
  return (
    <section aria-label={title} className="space-y-3">
      <div className="flex items-end justify-between gap-3">
        <h2 className="text-2xl">{title}</h2>
        {to && <Link to={to} className="inline-flex min-h-11 items-center text-sm font-medium text-muted underline">{t("hub.seeAll")}</Link>}
      </div>
      {children}
    </section>
  );
}

const scroller = "no-scrollbar -mx-4 flex snap-x snap-mandatory gap-3 overflow-x-auto scroll-pl-4 px-4 pb-1 md:-mx-6 md:px-6";

function MiniParty({ p }: { p: FeedItem }) {
  const d = dateBadge(p.start_at);
  const photo = cardPhotos(p)[0];
  return (
    <Link to={`/p/${p.slug}`} className="press w-40 shrink-0 snap-start space-y-2">
      <div className="relative aspect-[4/5] overflow-hidden rounded-3xl bg-border shadow-soft">
        {photo && <img src={`${API_URL}${photo}`} alt="" width={160} height={200} loading="lazy" decoding="async" className="size-full object-cover" />}
        <div aria-hidden className="absolute inset-0 bg-gradient-to-t from-black/60 to-transparent" />
        <span className="absolute left-2.5 top-2.5 rounded-xl bg-white/90 px-2 py-1 text-center text-[10px] font-semibold uppercase leading-tight text-black"><span className="block font-serif text-lg normal-case leading-none">{d.day}</span>{d.mon}</span>
        <span className="absolute bottom-2.5 left-2.5 rounded-full bg-sun px-2.5 py-0.5 text-xs font-bold text-black">{p.price_from_paise === 0 ? "free" : formatPrice(p.price_from_paise)}</span>
      </div>
      <p className="line-clamp-2 text-sm font-medium leading-tight">{p.title}</p>
    </Link>
  );
}

function Rails({ items, empty, icon }: { items: FeedItem[] | undefined; empty: string; icon: ReactNode }) {
  if (!items) return <div className="flex gap-3"><Skeleton className="h-60 w-40 shrink-0 !rounded-3xl" /><Skeleton className="h-60 w-40 shrink-0 !rounded-3xl" /></div>;
  if (items.length === 0) return <p className="flex items-center gap-3 rounded-2xl bg-surface p-4 text-sm text-muted shadow-soft ring-1 ring-border/60"><span aria-hidden>{icon}</span>{empty}</p>;
  return <div className={scroller}>{items.map((p) => <MiniParty key={p.id} p={p} />)}</div>;
}

export function SavedRail() {
  const t = useT();
  const q = useQuery({ queryKey: ["saved", "list"], queryFn: () => api<FeedPage>("/me/saved"), retry: false });
  return (
    <Rail title={t("hub.saved")} to="/saved">
      <Rails items={q.isError ? [] : q.data?.items} empty={t("hub.savedEmpty")} icon={<Heart className="size-5 shrink-0" />} />
    </Rail>
  );
}

/** New parties from hosts you follow: the open feed, narrowed to the people you follow. */
export function FollowedRail() {
  const t = useT();
  const following = useQuery({ queryKey: ["following"], queryFn: () => api<BlockedPerson[]>("/me/following"), retry: false });
  const feed = useQuery({ queryKey: ["feed", "hub"], queryFn: () => api<FeedPage>("/parties?limit=50"), retry: false, enabled: following.isSuccess && following.data.length > 0 });
  const names = new Set((following.data ?? []).map((h) => h.username));
  const items = following.isError || (following.isSuccess && names.size === 0) ? [] : feed.data?.items.filter((p) => names.has(p.host.username));
  return (
    <Rail title={t("hub.following")} to="/following">
      <Rails items={items} empty={t("hub.followingEmpty")} icon={<Heart className="size-5 shrink-0" />} />
    </Rail>
  );
}

export function PastParties() {
  const t = useT();
  const q = useQuery({ queryKey: ["my-bookings", "past"], queryFn: () => api<BookingOut[]>("/me/bookings?scope=past"), retry: false });
  const done = (q.data ?? []).filter((b) => b.status === "completed" || b.status === "checked_in").slice(0, 3);
  if (done.length === 0) return null;
  return (
    <Rail title={t("hub.past")}>
      <p className="-mt-1 text-sm text-muted">{t("hub.pastText")}</p>
      <ul className="space-y-2">
        {done.map((b) => (
          <li key={b.id}>
            <Link to={`/tickets/${b.id}`} className="press flex min-h-14 items-center gap-3 rounded-2xl bg-surface p-3 shadow-soft ring-1 ring-border/60">
              {b.cover_url ? <img src={`${API_URL}${b.cover_url}`} alt="" width={48} height={48} loading="lazy" className="size-12 shrink-0 rounded-xl object-cover" /> : <div aria-hidden className="size-12 shrink-0 rounded-xl bg-border/60" />}
              <span className="min-w-0 flex-1 truncate font-medium">{b.party_title}</span>
              <span className="inline-flex items-center gap-1 rounded-full bg-sun px-3 py-1.5 text-xs font-bold text-black"><Star aria-hidden className="size-3.5 fill-current" />{t("hub.rate")}</span>
            </Link>
          </li>
        ))}
      </ul>
    </Rail>
  );
}
