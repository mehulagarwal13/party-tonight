import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Camera, X } from "lucide-react";
import { useRef, useState } from "react";
import { Avatar } from "../../../components/ui/Avatar";
import { api, ApiError } from "../../../lib/api";
import { useFlag } from "../../../lib/flags";
import type { MemoryOut } from "../../../lib/types";

const API_URL = import.meta.env.VITE_API_URL ?? "";

/** Photos from the night: everyone sees them, people who were there add them. */
export function MemoriesSection({ partyId, canPost, canModerate }: { partyId: string; canPost?: boolean; canModerate?: boolean }) {
  const qc = useQueryClient();
  const key = ["memories", partyId];
  const q = useQuery({ queryKey: key, queryFn: () => api<MemoryOut[]>(`/parties/${partyId}/memories`), retry: false });
  const file = useRef<HTMLInputElement>(null);
  const [error, setError] = useState<string | null>(null);
  const post = useMutation({
    mutationFn: (f: File) => { const form = new FormData(); form.append("file", f); return api<MemoryOut>(`/parties/${partyId}/memories`, { method: "POST", body: form }); },
    onSuccess: () => { setError(null); void qc.invalidateQueries({ queryKey: key }); },
    onError: (e) => setError(e instanceof ApiError ? e.message : "Could not add the photo."),
  });
  const remove = useMutation({
    mutationFn: (id: string) => api(`/memories/${id}`, { method: "DELETE" }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: key }),
  });
  const allowed = useFlag("memories");
  const items = q.data ?? [];
  if ((!canPost || !allowed) && items.length === 0) return null;
  return (
    <section className="space-y-3" aria-label="Photos from the night">
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-2xl">From the night</h2>
        {canPost && allowed && (
          <>
            <input ref={file} type="file" accept="image/*" hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) post.mutate(f); e.target.value = ""; }} />
            <button type="button" disabled={post.isPending} onClick={() => file.current?.click()} className="inline-flex h-10 items-center gap-2 rounded-full border border-border-strong/40 bg-surface px-4 text-sm font-medium transition active:scale-95 disabled:opacity-50"><Camera aria-hidden className="size-4" />{post.isPending ? "Adding…" : "Add a photo"}</button>
          </>
        )}
      </div>
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      {items.length === 0 ? <p className="text-sm text-muted">No photos yet. Be the first to add one.</p> : (
        <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3">
          {items.map((m) => (
            <li key={m.id} className="relative overflow-hidden rounded-2xl bg-border">
              <img src={`${API_URL}${m.photo_url}`} alt={m.caption || (m.author_first_name ? `Photo by ${m.author_first_name}` : "Photo from the night")} loading="lazy" className="aspect-square w-full object-cover" />
              <div className="absolute inset-x-0 bottom-0 flex items-center gap-2 bg-gradient-to-t from-black/70 to-transparent p-2 text-xs text-white">
                {m.author_first_name && <Avatar url={m.author_photo_url} name={m.author_first_name} size={20} />}<span className="truncate">{m.caption || m.author_first_name}</span>
              </div>
              {(m.mine || canModerate) && <button type="button" aria-label="Remove this photo" onClick={() => { if (window.confirm("Remove this photo?")) remove.mutate(m.id); }} className="absolute right-1.5 top-1.5 grid size-8 place-items-center rounded-full bg-black/60 text-white"><X aria-hidden className="size-4" /></button>}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
