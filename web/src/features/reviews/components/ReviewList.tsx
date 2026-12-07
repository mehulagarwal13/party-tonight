import { useInfiniteQuery } from "@tanstack/react-query";
import { Avatar } from "../../../components/ui/Avatar";
import { useT } from "../../../i18n";
import { Button } from "../../../components/ui/Button";
import { Skeleton } from "../../../components/ui/Skeleton";
import { api } from "../../../lib/api";
import type { ReviewsOut } from "../../../lib/types";
import { Stars } from "./Stars";

const when = (iso: string) => new Date(iso).toLocaleDateString("en-IN", { month: "short", year: "numeric" });

/** What people said about someone. `pageSize` 3 gives a short list; the profile page loads more. */
export function ReviewList({ username, pageSize = 10, more = true }: { username: string; pageSize?: number; more?: boolean }) {
  const t = useT();
  const q = useInfiniteQuery({
    queryKey: ["reviews", username, pageSize],
    queryFn: ({ pageParam }) => api<ReviewsOut>(`/u/${encodeURIComponent(username)}/reviews?limit=${pageSize}${pageParam ? `&cursor=${encodeURIComponent(pageParam)}` : ""}`),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (last) => last.next_cursor ?? undefined,
    retry: false,
  });
  const items = q.data?.pages.flatMap((p) => p.items) ?? [];
  if (q.isPending) return <Skeleton className="h-24" />;
  if (q.isError && !q.data) return null;
  if (items.length === 0) return <p className="text-sm text-muted">{t("reviews.none")}</p>;
  return (
    <div className="space-y-3">
      <ul className="space-y-3">
        {items.map((r) => (
          <li key={r.id} className="space-y-2 rounded-2xl bg-surface p-4 shadow-soft ring-1 ring-border/60">
            <div className="flex items-center gap-3">
              <Avatar url={r.author_photo_url} name={r.author_first_name} size={36} />
              <div className="min-w-0 flex-1 leading-tight">
                <p className="text-sm font-medium">{r.author_first_name}</p>
                <p className="truncate text-xs text-muted">{r.party_title ? `${r.party_title} · ` : ""}{when(r.created_at)}</p>
              </div>
              <span className="flex items-center gap-1.5 text-sm font-medium"><Stars value={r.stars} size={14} /><span className="sr-only">{r.stars} out of 5</span></span>
            </div>
            {r.text && <p className="text-[15px] leading-relaxed">{r.text}</p>}
          </li>
        ))}
      </ul>
      {more && q.hasNextPage && <Button variant="outline" full loading={q.isFetchingNextPage} onClick={() => void q.fetchNextPage()}>Show more reviews</Button>}
    </div>
  );
}
