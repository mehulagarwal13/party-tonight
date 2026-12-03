import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { LocateFixed, PartyPopper, Search } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import { Button } from "../../../components/ui/Button";
import { Skeleton } from "../../../components/ui/Skeleton";
import { api } from "../../../lib/api";
import type { Key } from "../../../i18n/en";
import { useI18n, useT } from "../../../i18n";
import { dayLabel } from "../../../lib/datetime";
import { vibeLabel } from "../../../lib/vibes";
import type { FeedPage } from "../../../lib/types";
import { PartyCard } from "../components/PartyCard";
import { clearSheetFilters, feedQuery, sheetActive, toggleParam, type FilterKey } from "../format";
import { FilterMenu, type Section } from "../components/FilterMenu";
import { FilterPill } from "../components/FilterPill";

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
  const { lang } = useI18n();
  const [menu, setMenu] = useState<Section | null>(null);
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

  const setRadius = (km: number) => {
    const next = new URLSearchParams(params);
    next.set("radius_km", String(km));
    setParams(next, { replace: true });
  };
  const activeKeys = sheetActive(params);
  const clearAll = () => setParams(clearSheetFilters(params), { replace: true });
  const activeLabel = (k: (typeof activeKeys)[number]): string => {
    const v = params.get(k) ?? "";
    if (k === "when") return t(`home.when.${v}` as Key);
    if (k === "on") return new Date(`${v}T12:00:00`).toLocaleDateString(lang === "hi" ? "hi-IN" : "en-IN", { day: "numeric", month: "short" });
    if (k === "max_price") return t(`home.price.${v}` as Key);
    if (k === "size") return t(`home.size.${v}` as Key);
    if (k === "alcohol") return t(`home.alcohol.${v}` as Key);
    return vibeLabel(v); // vibe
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
        <h1 className="text-3xl font-semibold leading-tight tracking-tight [text-wrap:balance] md:text-4xl">{t("home.title")}</h1>
        <Link to="/about" className="shrink-0 pb-1 text-sm text-muted underline hover:text-text">{t("home.how")}</Link>
      </header>

      <div className="z-20 -mx-4 space-y-3 bg-background/85 px-4 py-3 backdrop-blur-xl md:sticky md:top-[61px] md:-mx-6 md:px-6">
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
        <div className="flex flex-wrap items-center gap-2" role="group" aria-label={t("home.label.when")}>
          <FilterPill label={params.get("on") || params.get("when") ? activeLabel(params.get("on") ? "on" : "when") : t("home.pill.date")} active={Boolean(params.get("on") || params.get("when"))} onClick={() => setMenu("date")} />
          <FilterPill label={params.get("max_price") ? activeLabel("max_price") : t("home.pill.price")} active={Boolean(params.get("max_price"))} onClick={() => setMenu("price")} />
          <FilterPill label={params.get("size") ? activeLabel("size") : t("home.pill.size")} active={Boolean(params.get("size"))} onClick={() => setMenu("size")} />
          <FilterPill label={params.get("vibe") ? activeLabel("vibe") : t("home.pill.vibe")} active={Boolean(params.get("vibe"))} onClick={() => setMenu("vibe")} />
          <FilterPill label={params.get("alcohol") ? activeLabel("alcohol") : t("home.pill.alcohol")} active={Boolean(params.get("alcohol"))} onClick={() => setMenu("alcohol")} />
          {near ? (
            <FilterPill active icon={<LocateFixed aria-hidden className="size-4" />} label={t("home.nearOn", { n: params.get("radius_km") ?? "10" })} onClick={() => setMenu("distance")} />
          ) : (
            <button type="button" onClick={toggleNear} className="flex h-10 shrink-0 items-center gap-2 rounded-full border border-border-strong/40 bg-surface px-4 text-sm font-medium transition hover:border-border-strong active:scale-95">
              <LocateFixed aria-hidden className="size-4" />{t("home.near")}
            </button>
          )}
          {activeKeys.length > 0 && <button type="button" onClick={clearAll} className="min-h-10 px-2 text-sm text-muted underline hover:text-text">{t("home.clearAll")}</button>}
        </div>
        <FilterMenu section={menu} onClose={() => setMenu(null)} params={params} set={set} setDay={setDay} setRadius={setRadius} vibes={vibes.data ?? []} onNearOff={toggleNear} />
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
