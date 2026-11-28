import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Button } from "../../../components/ui/Button";
import { FilterChip } from "../../../components/ui/FilterChip";
import { Skeleton } from "../../../components/ui/Skeleton";
import { api } from "../../../lib/api";
import type { FeedPage } from "../../../lib/types";
import { PartyCard } from "../components/PartyCard";
import { ALCOHOL_CHIPS, feedQuery, PRICE_CHIPS, SIZE_CHIPS, toggleParam, WHEN_TABS, type FilterKey } from "../format";

function CardSkeleton() {
  return (
    <div className="overflow-hidden rounded-2xl border border-border bg-surface" aria-hidden>
      <Skeleton className="aspect-[4/3] w-full !rounded-none" />
      <div className="space-y-3 p-4">
        <Skeleton className="h-4 w-1/3" />
        <Skeleton className="h-6 w-3/4" />
        <Skeleton className="h-4 w-1/2" />
      </div>
    </div>
  );
}

export function HomePage() {
  const [params, setParams] = useSearchParams();
  const set = (key: FilterKey, value: string) => setParams(toggleParam(params, key, value), { replace: true });
  const vibes = useQuery({ queryKey: ["vibes"], queryFn: () => api<string[]>("/vibes"), staleTime: Infinity });

  // The area box keeps its own text and updates the URL after a pause, so we do not search per keystroke.
  const [area, setArea] = useState(params.get("area") ?? "");
  useEffect(() => {
    const t = setTimeout(() => {
      if ((params.get("area") ?? "") !== area.trim()) {
        const next = new URLSearchParams(params);
        if (area.trim()) next.set("area", area.trim());
        else next.delete("area");
        setParams(next, { replace: true });
      }
    }, 350);
    return () => clearTimeout(t);
  }, [area, params, setParams]);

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

  return (
    <section className="space-y-4 py-2">
      <h1 className="text-3xl leading-tight">Small parties, real people</h1>
      <ul className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted" aria-label="Why it is safe">
        <li>✓ Every guest and host is verified</li>
        <li>✓ The address is shared only after you book</li>
        <li>✓ Money is held until the party happens</li>
      </ul>

      <div className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1" aria-label="When">
        {WHEN_TABS.map(([value, label]) => (
          <FilterChip key={label} label={label} active={(params.get("when") ?? "") === value} onClick={() => set("when", value)} />
        ))}
      </div>

      <input
        type="search"
        value={area}
        onChange={(e) => setArea(e.target.value)}
        placeholder="Search area, e.g. Hauz Khas"
        aria-label="Search area"
        maxLength={60}
        className="h-12 w-full rounded-xl border border-border bg-surface px-4 text-base outline-none focus:border-primary"
      />

      <div className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1">
        {PRICE_CHIPS.map(([v, l]) => <FilterChip key={v} label={l} active={params.get("max_price") === v} onClick={() => set("max_price", v)} />)}
        {SIZE_CHIPS.map(([v, l]) => <FilterChip key={v} label={l} active={params.get("size") === v} onClick={() => set("size", v)} />)}
        {ALCOHOL_CHIPS.map(([v, l]) => <FilterChip key={v} label={l} active={params.get("alcohol") === v} onClick={() => set("alcohol", v)} />)}
        {vibes.data?.map((v) => <FilterChip key={v} label={v} active={params.get("vibe") === v} onClick={() => set("vibe", v)} />)}
      </div>

      {feed.isPending && <div className="space-y-4"><CardSkeleton /><CardSkeleton /></div>}
      {feed.isError && (
        <div role="alert" className="space-y-3 py-8 text-center">
          <p className="text-danger">Could not load parties.</p>
          <Button variant="outline" onClick={() => void feed.refetch()}>Try again</Button>
        </div>
      )}
      {feed.isSuccess && items.length === 0 && (
        <div className="space-y-3 py-12 text-center">
          <p className="font-serif text-xl">No parties match</p>
          <p className="text-sm text-muted">Try another day or clear a filter.</p>
          {anyFilter && <Button variant="outline" onClick={() => { setArea(""); setParams({}, { replace: true }); }}>Clear filters</Button>}
        </div>
      )}

      <ul className="space-y-5">
        {items.map((p) => <li key={p.id}><PartyCard party={p} /></li>)}
      </ul>
      {isFetchingNextPage && <CardSkeleton />}
      <div ref={sentinel} aria-hidden />
      {hasNextPage && !isFetchingNextPage && <Button variant="outline" full onClick={() => void fetchNextPage()}>Show more</Button>}
    </section>
  );
}
