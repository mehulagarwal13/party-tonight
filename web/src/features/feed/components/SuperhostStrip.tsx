import { useQuery } from "@tanstack/react-query";
import { Crown } from "lucide-react";
import { Link } from "react-router-dom";
import { useT } from "../../../i18n";
import { api } from "../../../lib/api";
import { dayLabel } from "../../../lib/datetime";
import type { FeedPage } from "../../../lib/types";
import { cardPhotos } from "../format";

const API_URL = import.meta.env.VITE_API_URL ?? "";

/** "Superhost picks": upcoming parties by hosts who earned the badge. Hidden when there are none. */
export function SuperhostStrip() {
  const t = useT();
  const q = useQuery({ queryKey: ["feed", "superhost"], queryFn: () => api<FeedPage>("/parties?superhost=true&limit=10"), staleTime: 5 * 60_000 });
  const items = q.data?.items ?? [];
  if (items.length === 0) return null;
  return (
    <section aria-label={t("superhost.picks")} className="space-y-3">
      <h2 className="flex items-center gap-2 font-sans text-sm font-bold uppercase tracking-widest text-muted"><Crown aria-hidden className="size-4 fill-sun text-amber-700" />{t("superhost.picks")}</h2>
      <ul className="no-scrollbar -mx-4 flex snap-x gap-3 overflow-x-auto scroll-pl-4 px-4 pb-1 md:-mx-6 md:px-6">
        {items.map((p) => {
          const photo = cardPhotos(p)[0];
          return (
            <li key={p.id} className="w-40 shrink-0 snap-start">
              <Link to={`/p/${p.slug}`} className="press block space-y-1.5">
                {photo ? <img src={`${API_URL}${photo}`} alt="" width={160} height={112} loading="lazy" decoding="async" className="h-28 w-40 rounded-2xl bg-border object-cover" /> : <span className="block h-28 w-40 rounded-2xl bg-border" />}
                <span className="line-clamp-2 text-sm font-medium leading-tight">{p.title}</span>
                <span className="block text-xs text-muted">{p.host.first_name} · {dayLabel(p.start_at)}</span>
              </Link>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
