import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { CalendarDays, LocateFixed, PartyPopper, Search } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import { Button } from "../../../components/ui/Button";
import { FilterChip } from "../../../components/ui/FilterChip";
import { Skeleton } from "../../../components/ui/Skeleton";
import { api } from "../../../lib/api";
import type { Key } from "../../../i18n/en";
import { useT } from "../../../i18n";
import { dayLabel } from "../../../lib/datetime";
import type { FeedPage } from "../../../lib/types";
import { PartyCard } from "../components/PartyCard";
import { ALCOHOL_CHIPS, feedQuery, PRICE_CHIPS, SIZE_CHIPS, toggleParam, WHEN_TABS, type FilterKey } from "../format";

function CardSkeleton() {
  return (
    <div className="overflow-hidden rounded-[28px] bg-surface shadow-soft ring-1 ring-border/60" aria-hidden>
      <Skeleton className="aspect-[4/5] w-full !rounded-none sm:aspect-[5/4] lg:aspect-[4/5]" />
      <div className="flex items-center gap-3 p-4">
        <Skeleton className="size-10 !rounded-full" />
        <div className="flex-1 space-y-2"><Skeleton className="h-3.5 w-1/3" /><Skeleton className="h-3 w-1/2" /></div>
        <Skeleton className="h-6 w-16" />
      </div>
    </div>
  );
}

export function HomePage() {
  const t = useT();
  const [params, setParams] = useSearchParams();
  const set = (key: FilterKey, value: string) => setParams(toggleParam(params, key, value), { replace: true });
  const vibes = useQuery({ queryKey: ["vibes"], queryFn: () => api<string[]>("/vibes"), staleTime: Infinity });

  // The area box keeps its own text and updates the URL after a pause, so we do not search per keystroke.
  const [area, setArea] = useState(params.get("q") ?? params.get("area") ?? "");
  useEffect(() => {
    const t = setTimeout(() => {
      if ((params.get("q") ?? "") !== area.trim()) {
        const next = new URLSearchParams(params);
        next.delete("area"); // older links used "area"; the search box now finds words anywhere
        if (area.trim()) next.set("q", area.trim());
        else next.delete("q");
        setParams(next, { replace: true });
      }
    }, 350);
    return () => clearTimeout(t);
  }, [area, params, setParams]);

  // "Near me": ask the browser once, keep only a rounded point (about 1 km) in the link.
  const [nearError, setNearError] = useState(false);
  const near = params.get("lat") && params.get("lng");
  const toggleNear = () => {
    const next = new URLSearchParams(params);
    if (near) {
      for (const k of ["lat", "lng", "radius_km"]) next.delete(k);
      setParams(next, { replace: true });
      return;
    }
    navigator.geolocation?.getCurrentPosition(
      (pos) => {
        next.set("lat", pos.coords.latitude.toFixed(2));
        next.set("lng", pos.coords.longitude.toFixed(2));
        next.set("radius_km", "10");
        setNearError(false);
        setParams(next, { replace: true });
      },
      () => setNearError(true),
      { timeout: 8000, maximumAge: 600000 },
    );
  };
  const setDay = (value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set("on", value);
    else next.delete("on");
    setParams(next, { replace: true });
  };

  const query = feedQuery(params);
  const feed = useInfiniteQuery({
    queryKey: ["feed", query],
    queryFn: ({ pageParam }) => api<FeedPage>(`/parties?${feedQuery(params, pageParam)}`),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });

  // Load the next page when the sentinel scrolls into view.
  const sentinel = useRef<HTMLDivElement>(null);
  const { hasNextPage, isFetchingNextPage, fetchNextPage } = feed;
  useEffect(() => {
    const el = sentinel.current;
    if (!el || !hasNextPage) return;
    const io = new IntersectionObserver((e) => e[0].isIntersecting && !isFetchingNextPage && void fetchNextPage(), { rootMargin: "400px" });
    io.observe(el);
    return () => io.disconnect();
  }, [hasNextPage, isFetchingNextPage, fetchNextPage]);

  const items = feed.data?.pages.flatMap((p) => p.items) ?? [];
  const anyFilter = [...params.keys()].length > 0;
  // Group the feed by day so it reads like a what's-on guide.
  const groups: { label: string; parties: typeof items }[] = [];
  for (const item of items) {
    const label = dayLabel(item.start_at);
    const last = groups[groups.length - 1];
    if (last?.label === label) last.parties.push(item);
    else groups.push({ label, parties: [item] });
  }
  let n = 0;

  return (
    <section className="space-y-6 py-2">
      <header className="flex items-end justify-between gap-4 pt-2 md:pt-6">
        <h1 className="text-4xl leading-[1.05] [text-wrap:balance] md:text-5xl">{t("home.title")}</h1>
        <Link to="/about" className="shrink-0 pb-1 text-sm text-muted underline hover:text-text">{t("home.how")}</Link>
      </header>

      <div className="sticky top-0 z-20 -mx-4 space-y-3 bg-background/85 px-4 py-3 backdrop-blur-xl md:top-[61px] md:-mx-6 md:px-6">
        <div className="relative">
          <Search aria-hidden className="pointer-events-none absolute left-4 top-1/2 size-5 -translate-y-1/2 text-muted" />
          <input
            type="search"
            value={area}
            onChange={(e) => setArea(e.target.value)}
            placeholder={t("home.search")}
            aria-label={t("home.searchLabel")}
            maxLength={60}
            className="h-13 w-full rounded-2xl border border-border-strong/40 bg-surface pl-12 pr-4 text-base shadow-soft outline-none transition focus:border-primary focus:ring-4 focus:ring-primary/10"
          />
        </div>
        <div className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1 [scrollbar-width:none] md:mx-0 md:px-0" aria-label="When">
          {WHEN_TABS.map(([value]) => (
            <FilterChip key={value} label={t(`home.when.${value || "all"}` as Key)} active={(params.get("when") ?? "") === value} onClick={() => set("when", value)} />
          ))}
          <label className={`flex h-10 shrink-0 cursor-pointer items-center gap-2 rounded-full border px-4 text-sm font-medium transition ${params.get("on") ? "border-primary bg-primary text-on-primary shadow-soft" : "border-border-strong/40 bg-surface text-text"}`}>
            <CalendarDays aria-hidden className="size-4" />
            <span className="sr-only">{t("home.date")}</span>
            <input type="date" value={params.get("on") ?? ""} onChange={(e) => setDay(e.target.value)} aria-label={t("home.date")} className="w-[7.5rem] bg-transparent text-sm outline-none [color-scheme:inherit]" />
          </label>
          <button type="button" aria-pressed={Boolean(near)} onClick={toggleNear} className={`flex h-10 shrink-0 items-center gap-2 rounded-full border px-4 text-sm font-medium transition active:scale-95 ${near ? "border-primary bg-primary text-on-primary shadow-soft" : "border-border-strong/40 bg-surface text-text"}`}>
            <LocateFixed aria-hidden className="size-4" />{near ? t("home.nearOn", { n: params.get("radius_km") ?? "10" }) : t("home.near")}
          </button>
          <span aria-hidden className="mx-1 w-px shrink-0 bg-border-strong/30" />
          {PRICE_CHIPS.map(([v]) => <FilterChip key={v} label={t(`home.price.${v}` as Key)} active={params.get("max_price") === v} onClick={() => set("max_price", v)} />)}
          {SIZE_CHIPS.map(([v]) => <FilterChip key={v} label={t(`home.size.${v}` as Key)} active={params.get("size") === v} onClick={() => set("size", v)} />)}
          {ALCOHOL_CHIPS.map(([v]) => <FilterChip key={v} label={t(`home.alcohol.${v}` as Key)} active={params.get("alcohol") === v} onClick={() => set("alcohol", v)} />)}
          {vibes.data?.map((v) => <FilterChip key={v} label={v} active={params.get("vibe") === v} onClick={() => set("vibe", v)} />)}
        </div>
      </div>

      {nearError && <p role="alert" className="text-sm text-danger">{t("home.nearDenied")}</p>}
      {feed.isPending && <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3"><CardSkeleton /><CardSkeleton /><CardSkeleton /></div>}
      {feed.isError && (
        <div role="alert" className="space-y-3 py-12 text-center">
          <p className="text-danger">{t("home.error")}</p>
          <Button variant="outline" onClick={() => void feed.refetch()}>{t("home.retry")}</Button>
        </div>
      )}
      {feed.isSuccess && items.length === 0 && (
        <div className="mx-auto max-w-sm space-y-4 py-14 text-center">
          <div aria-hidden className="mx-auto grid size-20 place-items-center rounded-full bg-surface shadow-soft ring-1 ring-border/60"><PartyPopper className="size-9 text-muted" /></div>
          <p className="font-serif text-2xl">{t("home.empty.title")}</p>
          <p className="text-sm text-muted">{t("home.empty.text")}</p>
          {anyFilter && <Button variant="outline" onClick={() => { setArea(""); setParams({}, { replace: true }); }}>{t("home.clear")}</Button>}
        </div>
      )}

      {groups.map((g) => (
        <div key={g.label} className="space-y-4">
          <h2 className="flex items-center gap-3 font-serif text-2xl">
            {g.label === "Tonight" ? t("home.when.tonight") : g.label === "Tomorrow" ? t("home.tomorrow") : g.label}
            <span className="h-px flex-1 bg-border-strong/20" aria-hidden />
            <span className="font-sans text-xs font-medium text-muted">{g.parties.length === 1 ? t("home.party") : t("home.parties", { n: g.parties.length })}</span>
          </h2>
          <ul className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {g.parties.map((p) => <li key={p.id}><PartyCard party={p} index={n++} /></li>)}
          </ul>
        </div>
      ))}
      {isFetchingNextPage && <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3"><CardSkeleton /></div>}
      <div ref={sentinel} aria-hidden />
      {hasNextPage && !isFetchingNextPage && <Button variant="outline" full onClick={() => void fetchNextPage()}>{t("home.more")}</Button>}
    </section>
  );
}
