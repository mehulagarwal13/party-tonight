import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Ban } from "lucide-react";
import { useState } from "react";
import { Button } from "../../../components/ui/Button";
import { api, ApiError } from "../../../lib/api";
import type { BlockedPerson } from "../../../lib/types";

/** Block or unblock someone. Blocking is quiet: they are not told, and nothing paid is cancelled. */
export function BlockButton({ username, name }: { username: string; name: string }) {
  const qc = useQueryClient();
  const blocks = useQuery({ queryKey: ["blocks"], queryFn: () => api<BlockedPerson[]>("/me/blocks"), retry: false });
  const [asking, setAsking] = useState(false);
  const blocked = blocks.data?.some((b) => b.username === username) ?? false;
  const change = useMutation({
    mutationFn: (block: boolean) => api(`/me/blocks/${encodeURIComponent(username)}`, { method: block ? "PUT" : "DELETE" }),
    onSuccess: () => { setAsking(false); void qc.invalidateQueries({ queryKey: ["blocks"] }); void qc.invalidateQueries({ queryKey: ["feed"] }); },
  });
  if (!blocks.data) return null;
  if (blocked) return <Button variant="outline" className="h-10 px-4 text-sm" loading={change.isPending} onClick={() => change.mutate(false)}>Unblock {name}</Button>;
  if (!asking) return <Button variant="ghost" className="h-10 px-4 text-sm text-muted" onClick={() => setAsking(true)}><Ban aria-hidden className="size-4" />Block {name}</Button>;
  return (
    <div role="alertdialog" aria-label={`Block ${name}`} className="space-y-3 rounded-2xl border border-danger p-4 text-sm">
      <p className="font-medium text-danger">Block {name}?</p>
      <p>Neither of you will be able to book each other's parties or send messages, and you will not see each other's parties. {name} is not told. Anything already paid stays as it is.</p>
      {change.isError && <p role="alert" className="text-danger">{change.error instanceof ApiError ? change.error.message : "Something went wrong."}</p>}
      <div className="flex gap-3"><Button variant="outline" onClick={() => setAsking(false)}>Cancel</Button><Button full loading={change.isPending} onClick={() => change.mutate(true)}>Yes, block</Button></div>
    </div>
  );
}
