import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "../../../components/ui/Button";
import { Input } from "../../../components/ui/Input";
import { Skeleton } from "../../../components/ui/Skeleton";
import { api, ApiError } from "../../../lib/api";
import { formatPrice } from "../../../lib/money";
import type { PromoOut } from "../../../lib/types";

/** Discount codes. A host's codes are paid for by the host; the admin's are paid for by the platform. */
export function CodesPanel({ base, who }: { base: string; who: "host" | "platform" }) {
  const qc = useQueryClient();
  const key = ["codes", base];
  const list = useQuery({ queryKey: key, queryFn: () => api<PromoOut[]>(base) });
  const [code, setCode] = useState("");
  const [kind, setKind] = useState<"percent" | "flat">("percent");
  const [value, setValue] = useState("10");
  const [uses, setUses] = useState("");
  const [days, setDays] = useState("");
  const [first, setFirst] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const create = useMutation({
    mutationFn: () =>
      api<PromoOut>(base, {
        method: "POST",
        body: JSON.stringify({
          code: code.trim(), kind,
          value: kind === "flat" ? Math.round(Number(value) * 100) : Number(value),
          max_uses: uses ? Number(uses) : null,
          expires_at: days ? new Date(Date.now() + Number(days) * 86_400_000).toISOString() : null,
          first_booking_only: first,
        }),
      }),
    onSuccess: () => { setCode(""); setError(null); void qc.invalidateQueries({ queryKey: key }); },
    onError: (e) => setError(e instanceof ApiError ? e.message : "Could not save the code."),
  });
  const toggle = useMutation({
    mutationFn: (c: PromoOut) => api(`${base}/${c.id}`, { method: "PATCH", body: JSON.stringify({ active: !c.active }) }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: key }),
  });

  return (
    <div className="space-y-5">
      <p className="text-sm text-muted">
        {who === "host"
          ? "Share a code with people you want to reward. The discount comes off your ticket price, and each person can use a code once."
          : "Platform codes are paid for by us. The host still earns the full price."}
      </p>
      <form className="grid gap-3 rounded-2xl border border-border bg-surface p-4 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); create.mutate(); }}>
        <Input label="Code" value={code} onChange={(e) => setCode(e.target.value.toUpperCase())} maxLength={20} placeholder="4 to 20 letters and numbers" />
        <label className="block text-sm font-medium">Type
          <select value={kind} onChange={(e) => setKind(e.target.value as "percent" | "flat")} className="mt-1 h-12 w-full rounded-xl border border-border bg-background px-3 text-base">
            <option value="percent">Percent off</option>
            <option value="flat">Rupees off</option>
          </select>
        </label>
        <Input label={kind === "percent" ? "Percent (1-100)" : "Rupees off"} type="number" min={1} value={value} onChange={(e) => setValue(e.target.value)} />
        <Input label="Total uses (optional)" type="number" min={1} value={uses} onChange={(e) => setUses(e.target.value)} />
        <Input label="Valid for days (optional)" type="number" min={1} value={days} onChange={(e) => setDays(e.target.value)} />
        <label className="flex min-h-11 items-center gap-3 text-sm"><input type="checkbox" className="size-5 accent-primary" checked={first} onChange={(e) => setFirst(e.target.checked)} />First booking only</label>
        {error && <p role="alert" className="text-sm text-danger sm:col-span-2">{error}</p>}
        <Button type="submit" loading={create.isPending} disabled={code.trim().length < 4} className="sm:col-span-2">Create code</Button>
      </form>
      {list.isPending && <Skeleton className="h-20" />}
      {list.data?.length === 0 && <p className="py-6 text-center text-muted">No codes yet.</p>}
      <ul className="space-y-2">
        {list.data?.map((c) => (
          <li key={c.id} className="flex items-center justify-between gap-3 rounded-2xl border border-border bg-surface p-4">
            <div className="min-w-0">
              <p className="font-mono text-base font-medium">{c.code}{!c.active && <span className="ml-2 rounded-full bg-border px-2 py-0.5 font-sans text-xs text-muted">off</span>}</p>
              <p className="text-sm text-muted">{c.kind === "percent" ? `${c.value}% off` : `${formatPrice(c.value)} off`} · used {c.used}{c.max_uses ? ` of ${c.max_uses}` : ""}{c.first_booking_only ? " · first booking" : ""}{c.expires_at ? ` · until ${new Date(c.expires_at).toLocaleDateString()}` : ""}</p>
            </div>
            <Button variant="outline" className="h-10 px-4 text-sm" loading={toggle.isPending && toggle.variables?.id === c.id} onClick={() => toggle.mutate(c)}>{c.active ? "Turn off" : "Turn on"}</Button>
          </li>
        ))}
      </ul>
    </div>
  );
}
