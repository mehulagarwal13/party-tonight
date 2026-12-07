import { useInfiniteQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Button } from "../../../components/ui/Button";
import { PhoneAlerts } from "../components/PhoneAlerts";
import { Skeleton } from "../../../components/ui/Skeleton";
import { useT } from "../../../i18n";
import { api } from "../../../lib/api";
import type { NotificationPage } from "../../../lib/types";

/** Where an alert should take you (the place to act on it), if we know. */
function target(n: { kind: string; data?: Record<string, unknown> | null }): string | null {
  const d = n.data ?? {};
  if (typeof d.booking_id === "string") return `/tickets/${d.booking_id}`;
  if (typeof d.party_slug === "string") return `/p/${d.party_slug}`;
  if (n.kind === "booking_request") return typeof d.party_id === "string" ? `/host/p/${d.party_id}/guests` : "/host";
  if (n.kind === "rating_request") return "/tickets";
  if (n.kind === "season_prize") return "/leaderboard";
  if (n.kind === "superhost_earned" || n.kind === "superhost_lost") return "/host";
  if (typeof d.party_id === "string") return "/tickets";
  return null;
}

const when = (iso: string) => new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });

export function NotificationsPage() {
  const t = useT();
  const qc = useQueryClient();
  const list = useInfiniteQuery({
    queryKey: ["notifications"],
    queryFn: ({ pageParam }) => api<NotificationPage>(`/me/notifications?limit=20${pageParam ? `&cursor=${encodeURIComponent(pageParam)}` : ""}`),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (last) => last.next_cursor ?? undefined,
    refetchInterval: 30_000, // new messages appear without a reload
  });
  const readAll = useMutation({
    mutationFn: () => api("/me/notifications/read", { method: "POST", body: JSON.stringify({}) }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["notifications"] }),
  });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  const unread = list.data?.pages[0]?.unread ?? 0;

  return (
    <section className="space-y-4 py-2">
      <div className="flex items-center justify-between gap-3">
        <h1 className="text-3xl">{t("alerts.title")}{unread > 0 && <span className="ml-2 text-lg text-muted">({unread} new)</span>}</h1>
        {unread > 0 && <Button variant="outline" onClick={() => readAll.mutate()} loading={readAll.isPending}>{t("alerts.markRead")}</Button>}
      </div>
      <PhoneAlerts />
      {list.isPending && <Skeleton className="h-24" />}
      {list.isError && !list.data && <p role="alert" className="text-danger">Could not load your alerts. <button className="underline" onClick={() => void list.refetch()}>Try again</button></p>}
      {list.isSuccess && items.length === 0 && <p className="py-12 text-center text-muted">{t("alerts.empty")}</p>}
      <ul className="space-y-3">
        {items.map((n) => (
          <li key={n.id} className={`rounded-2xl border bg-surface p-4 ${n.read ? "border-border" : "border-primary"}`}>
            <p className="font-medium">{n.title}</p>
            <p className="text-sm">{n.body}</p>
            <p className="mt-1 flex items-center justify-between text-xs text-muted">
              <span>{when(n.created_at)}</span>
              {target(n) && <Link to={target(n)!} className="inline-block min-h-11 py-3 font-medium text-text underline">{t("alerts.open")}</Link>}
            </p>
          </li>
        ))}
      </ul>
      {list.hasNextPage && <Button variant="outline" full loading={list.isFetchingNextPage} onClick={() => void list.fetchNextPage()}>Show older</Button>}
    </section>
  );
}
