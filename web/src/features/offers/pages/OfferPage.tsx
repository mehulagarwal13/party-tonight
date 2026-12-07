import { useInfiniteQuery } from "@tanstack/react-query";
import { useEffect } from "react";
import { ArrowLeft } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { Button } from "../../../components/ui/Button";
import { LoadError } from "../../../components/ui/LoadError";
import { Skeleton } from "../../../components/ui/Skeleton";
import { api } from "../../../lib/api";
import type { FeedPage } from "../../../lib/types";
import { PartyCard } from "../../feed/components/PartyCard";
import { matchesParty } from "../format";
import { useActiveOffers } from "../useOffers";

const MAX_PAGES = 6; // 300 parties is more than the feed will ever hold for one offer

/** Where an offer card leads: the parties the offer covers, found by reading the feed. */
export function OfferPage() {
  const { id = "" } = useParams();
  const { offers, isPending, isError, refetch } = useActiveOffers();
  const offer = offers.find((o) => o.id === id);
  const feed = useInfiniteQuery({
    queryKey: ["feed", "offer", id],
    queryFn: ({ pageParam }) => api<FeedPage>(`/parties?limit=50${pageParam ? `&cursor=${encodeURIComponent(pageParam)}` : ""}`),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (last) => last.next_cursor ?? undefined,
    enabled: Boolean(offer),
  });
  const { hasNextPage, isFetchingNextPage, fetchNextPage } = feed;
  const pages = feed.data?.pages.length ?? 0;
  useEffect(() => {
    if (hasNextPage && !isFetchingNextPage && pages < MAX_PAGES) void fetchNextPage();
  }, [hasNextPage, isFetchingNextPage, pages, fetchNextPage]);

  const parties = (feed.data?.pages.flatMap((p) => p.items) ?? []).filter((p) => offer && matchesParty(offer, p));
  const loading = isPending || feed.isPending || (hasNextPage && pages < MAX_PAGES);

  return (
    <section className="space-y-5 py-2">
      <Link to="/" className="inline-flex min-h-11 items-center gap-2 text-sm text-muted"><ArrowLeft aria-hidden className="size-4" />Back to parties</Link>
      {isError && <LoadError message="Could not load this offer." onRetry={() => void refetch()} />}
      {!isPending && !isError && !offer && (
        <div className="space-y-3 py-12 text-center">
          <p className="font-serif text-2xl">This offer has ended</p>
          <Link to="/"><Button variant="outline">See all parties</Button></Link>
        </div>
      )}
      {offer && (
        <>
          <header className="space-y-1">
            <p className="font-serif text-4xl font-semibold leading-none">{offer.headline}</p>
            <h1 className="text-lg font-semibold">{offer.title}</h1>
            {offer.subtitle && <p className="text-sm text-muted">{offer.subtitle}</p>}
            <p className="text-sm text-muted">Applied automatically at checkout.</p>
          </header>
          {loading && <Skeleton className="h-64" />}
          {!loading && parties.length === 0 && <p className="py-10 text-center text-muted">No parties are open for this offer right now.</p>}
          <ul className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {parties.map((p, i) => <li key={p.id}><PartyCard party={p} index={i} /></li>)}
          </ul>
        </>
      )}
    </section>
  );
}
