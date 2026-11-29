import { useQuery } from "@tanstack/react-query";
import { Heart } from "lucide-react";
import { Link } from "react-router-dom";
import { Skeleton } from "../../../components/ui/Skeleton";
import { useT } from "../../../i18n";
import { api } from "../../../lib/api";
import type { FeedPage } from "../../../lib/types";
import { PartyCard } from "../../feed/components/PartyCard";

export function SavedPage() {
  const t = useT();
  const q = useQuery({ queryKey: ["saved", "list"], queryFn: () => api<FeedPage>("/me/saved") });
  return (
    <section className="space-y-5 py-2">
      <h1 className="text-4xl">{t("saved.title")}</h1>
      {q.isPending && <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3"><Skeleton className="aspect-[4/5]" /><Skeleton className="aspect-[4/5]" /></div>}
      {q.isError && !q.data && <p role="alert" className="text-danger">Could not load your saved parties. <button className="underline" onClick={() => void q.refetch()}>Try again</button></p>}
      {q.data?.items.length === 0 && (
        <div className="mx-auto max-w-sm space-y-3 py-14 text-center">
          <div aria-hidden className="mx-auto grid size-20 place-items-center rounded-full bg-surface shadow-soft ring-1 ring-border/60"><Heart className="size-9 text-muted" /></div>
          <p className="font-serif text-2xl">{t("saved.empty")}</p>
          <p className="text-sm text-muted">{t("saved.emptyText")}</p>
          <Link to="/" className="inline-block rounded-2xl bg-primary px-6 py-3 text-sm font-medium text-on-primary shadow-soft">{t("tickets.browse")}</Link>
        </div>
      )}
      <ul className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
        {q.data?.items.map((p, i) => <li key={p.id}><PartyCard party={p} index={i} /></li>)}
      </ul>
    </section>
  );
}
