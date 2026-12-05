import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "../../components/ui/Button";
import { Skeleton } from "../../components/ui/Skeleton";
import { api, ApiError } from "../../lib/api";

/** A button that asks for a reason (or note) first, then sends it. */
export function WithReason({ label, onSend, min = 5, variant = "outline", placeholder = "Reason" }: { label: string; onSend: (text: string) => Promise<unknown>; min?: number; variant?: "outline" | "primary"; placeholder?: string }) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const send = useMutation({
    mutationFn: () => onSend(text.trim()),
    onSuccess: () => { setOpen(false); setText(""); setError(null); },
    onError: (e) => setError(e instanceof ApiError ? e.message : "Something went wrong."),
  });
  if (!open) return <Button className="h-10 px-4 text-sm" variant={variant} onClick={() => setOpen(true)}>{label}</Button>;
  return (
    <form className="flex w-full flex-col gap-2" onSubmit={(e) => { e.preventDefault(); if (!send.isPending) send.mutate(); }}>
      <input aria-label={`${label}: reason`} autoFocus value={text} onChange={(e) => setText(e.target.value)} placeholder={placeholder} className="h-11 rounded-xl border border-border bg-background px-3 text-base outline-none focus:border-primary" />
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      <div className="flex gap-2">
        <Button type="submit" className="h-10 px-4 text-sm" disabled={text.trim().length < min} loading={send.isPending}>{label}</Button>
        <Button type="button" variant="ghost" className="h-10 px-4 text-sm" onClick={() => setOpen(false)}>Cancel</Button>
      </div>
    </form>
  );
}

/** A button that runs an admin action, shows that it is working, and shows why it failed. */
export function Act({ label, run, disabled }: { label: string; run: () => Promise<unknown>; disabled?: boolean }) {
  const qc = useQueryClient();
  const m = useMutation({ mutationFn: run, onSuccess: () => qc.invalidateQueries({ queryKey: ["admin"] }) });
  return (
    <div>
      <Button className="h-10 px-4 text-sm" disabled={disabled} loading={m.isPending} onClick={() => m.mutate()}>{label}</Button>
      {m.isError && <p role="alert" className="text-sm text-danger">{m.error instanceof ApiError ? m.error.message : "Something went wrong."}</p>}
    </div>
  );
}

export const Loading = () => <div className="space-y-3" aria-busy="true"><Skeleton className="h-24" /><Skeleton className="h-24" /></div>;
export const Failed = ({ retry }: { retry: () => void }) => <p role="alert" className="py-8 text-center text-danger">Could not load this list. <button className="underline" onClick={retry}>Try again</button></p>;

export const Row = ({ children }: { children: React.ReactNode }) => <li className="space-y-2 rounded-2xl border border-border bg-surface p-4">{children}</li>;
export const Empty = ({ what }: { what: string }) => <p className="py-8 text-center text-muted">No {what}.</p>;

export function useAdmin<T>(key: string, path: string) {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["admin", key, path], queryFn: () => api<T>(path) });
  const refresh = () => qc.invalidateQueries({ queryKey: ["admin"] });
  return { ...q, refresh };
}
export const post = (path: string, body?: object) => api(path, { method: "POST", body: JSON.stringify(body ?? {}) });

