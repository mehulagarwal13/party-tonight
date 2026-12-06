import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { useT } from "../../../i18n";
import { api } from "../../../lib/api";
import type { FeedPage } from "../../../lib/types";
import { untilText, useNow } from "../../../lib/useNow";
import { cardPhotos } from "../format";

const API_URL = import.meta.env.VITE_API_URL ?? "";

/** Round "stories" of the parties that start in the next day or are on right now, each with a time chip. Hidden when there are none. */
export function SoonStrip() {
  const t = useT();
  const now = useNow(60_000);
  const q = useQuery({ queryKey: ["feed", "soon"], queryFn: () => api<FeedPage>("/parties?limit=24"), staleTime: 60_000 });
  const items = (q.data?.items ?? [])
    .filter((p) => new Date(p.end_at).getTime() > now && new Date(p.start_at).getTime() < now + 24 * 3600_000)
    .slice(0, 10);
  if (q.isPending) return <div aria-hidden className="no-scrollbar -mx-4 flex gap-4 overflow-hidden px-4">{[0, 1, 2, 3, 4].map((i) => <div key={i} className="w-[72px] shrink-0 space-y-2"><div className="size-[72px] animate-shimmer rounded-full bg-[length:200%_100%] bg-gradient-to-r from-border/70 via-border/25 to-border/70" /><div className="mx-auto h-3 w-10 rounded-full bg-border/50" /></div>)}</div>;
  if (items.length === 0) return null;
  return (
    <section aria-label={t("feed.soon")} className="space-y-3">
      <h2 className="flex items-center gap-2 font-sans text-sm font-bold uppercase tracking-widest text-muted"><span className="text-text">01</span>{t("feed.soon")}</h2>
      <ul className="no-scrollbar -mx-4 flex snap-x gap-4 overflow-x-auto scroll-pl-4 px-4 pb-1 md:-mx-6 md:px-6">
        {items.map((p) => {
          const live = new Date(p.start_at).getTime() <= now;
          const photo = cardPhotos(p)[0];
          return (
            <li key={p.id} className="w-[76px] shrink-0 snap-start">
              <Link to={`/p/${p.slug}`} className="press flex min-h-11 flex-col items-center gap-1.5">
                <span className="relative block rounded-full bg-gradient-to-tr from-lime via-sun to-coral p-[3px]">
                  <span className="block rounded-full bg-background p-[2px]">
                    {photo ? <img src={`${API_URL}${photo}`} alt="" width={64} height={64} loading="lazy" decoding="async" className="size-16 rounded-full bg-border object-cover" /> : <span className="block size-16 rounded-full bg-border" />}
                  </span>
                  <span className={`absolute -bottom-1 left-1/2 -translate-x-1/2 whitespace-nowrap rounded-full px-2 py-0.5 text-[10px] font-extrabold ${live ? "bg-coral" : "bg-sun"} text-black ring-2 ring-background`}>{live ? t("feed.soonLive") : untilText(p.start_at, now)}</span>
                </span>
                <span className="mt-1 line-clamp-2 w-full text-center text-[11px] font-medium leading-tight">{p.title}</span>
              </Link>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
