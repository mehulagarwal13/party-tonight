import { useQuery } from "@tanstack/react-query";
import { Check } from "lucide-react";
import { Link } from "react-router-dom";
import { api } from "../../../lib/api";
import type { Checklist as ChecklistOut } from "../../../lib/types";

/** The way to a first booking. It goes away on its own once the first guest has booked. */
export function Checklist() {
  const q = useQuery({ queryKey: ["host-checklist"], queryFn: () => api<ChecklistOut>("/host/checklist"), retry: false });
  const c = q.data;
  if (!c || c.steps.every((s) => s.done)) return null;
  const next = c.steps.find((s) => !s.done);
  return (
    <section className="space-y-3 rounded-3xl bg-surface p-5 shadow-soft ring-1 ring-border/60" aria-label="Getting started">
      <div className="flex items-end justify-between gap-3"><h2 className="font-serif text-2xl">Getting started</h2><span className="text-sm text-muted">{c.done} of {c.total}</span></div>
      <div role="progressbar" aria-valuemin={0} aria-valuemax={c.total} aria-valuenow={c.done} className="h-2 overflow-hidden rounded-full bg-border"><div className="h-full bg-primary transition-all" style={{ width: `${(c.done / c.total) * 100}%` }} /></div>
      <ol className="space-y-2">
        {c.steps.map((s) => (
          <li key={s.key} className={`flex items-start gap-3 ${s.done ? "text-muted" : ""}`}>
            <span aria-hidden className={`mt-0.5 grid size-5 shrink-0 place-items-center rounded-full text-[11px] ${s.done ? "bg-success text-white" : "border border-border-strong/50"}`}>{s.done && <Check className="size-3" />}</span>
            <span className="min-w-0 text-sm">{s === next ? <Link to={s.to} className="font-medium underline">{s.title}</Link> : <span className={s.done ? "line-through" : ""}>{s.title}</span>}{s === next && <span className="block text-muted">{s.detail}</span>}</span>
          </li>
        ))}
      </ol>
    </section>
  );
}
