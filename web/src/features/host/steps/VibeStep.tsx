import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { z } from "zod";
import { FilterChip } from "../../../components/ui/FilterChip";
import { Input } from "../../../components/ui/Input";
import { Textarea } from "../../../components/ui/Textarea";
import { api, ApiError } from "../../../lib/api";
import type { PartyOut } from "../../../lib/types";
import { StepFooter } from "../components/StepFooter";
import { useAutosave } from "../useAutosave";
import { useAdvance } from "../useAdvance";
import { useStepSave } from "../useStepSave";
import type { StepProps } from "./types";

const API_URL = import.meta.env.VITE_API_URL ?? "";
const schema = z.object({
  vibe_tags: z.array(z.string()).max(5, "Choose at most 5"),
  description: z.string().max(1000, "At most 1000 characters"),
  playlist_url: z.string().refine((v) => v === "" || /^https:\/\//.test(v), "Use a link that starts with https://"),
});
type Values = z.infer<typeof schema>;

export function VibeStep({ party, onSaved, goTo }: StepProps & { party: PartyOut }) {
  const vibes = useQuery({ queryKey: ["vibes"], queryFn: () => api<string[]>("/vibes"), staleTime: Infinity });
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { vibe_tags: party.vibe_tags, description: party.description, playlist_url: party.playlist_url ?? "" },
  });
  const { register, handleSubmit, setError, setValue, control, formState } = form;
  const call = (v: Values) => api<PartyOut>(`/host/parties/${party.id}`, { method: "PATCH", body: JSON.stringify({ ...v, playlist_url: v.playlist_url || null }) });
  const save = useStepSave<Values>(setError, call);
  const { problems, advance } = useAdvance(2, party, onSaved, setError);
  const saved = useAutosave(form, schema, async (v) => onSaved(await call(v)), true);
  const { errors, isSubmitting } = formState;
  const tags = useWatch({ control, name: "vibe_tags" });
  const length = useWatch({ control, name: "description" }).trim().length;
  const toggle = (v: string) => setValue("vibe_tags", tags.includes(v) ? tags.filter((t) => t !== v) : [...tags, v].slice(0, 5), { shouldDirty: true });

  const [photoError, setPhotoError] = useState<string | null>(null);
  const fail = (e: unknown) => setPhotoError(e instanceof ApiError ? e.message : "Something went wrong. Try again.");
  const photo = (path: string, init?: RequestInit) => api<PartyOut>(`/host/parties/${party.id}${path}`, init);
  const upload = useMutation({
    mutationFn: async (files: File[]) => {
      let latest: PartyOut | undefined;
      for (const file of files) {
        const body = new FormData();
        body.append("file", file);
        latest = await photo("/photos", { method: "POST", body });
      }
      return latest!;
    },
    onSuccess: (p) => { setPhotoError(null); onSaved(p); },
    onError: fail,
  });
  const remove = useMutation({ mutationFn: (id: string) => photo(`/photos/${id}`, { method: "DELETE" }), onSuccess: (p) => onSaved(p), onError: fail });
  const reorder = useMutation({
    mutationFn: (ids: string[]) => photo("/photos/order", { method: "PATCH", body: JSON.stringify({ photo_ids: ids }) }),
    onSuccess: (p) => onSaved(p),
    onError: fail,
  });
  const move = (i: number, by: -1 | 1) => {
    const ids = party.photos.map((p) => p.id);
    [ids[i], ids[i + by]] = [ids[i + by], ids[i]];
    reorder.mutate(ids);
  };

  return (
    <form onSubmit={handleSubmit((v) => save(v, advance))} className="space-y-6" noValidate>
      <section className="space-y-2">
        <h2 className="text-xl">Vibe</h2>
        <p className="text-sm text-muted">Pick up to 5 that fit your party.</p>
        <div className="flex flex-wrap gap-2">
          {vibes.data?.map((v) => <FilterChip key={v} label={v} active={tags.includes(v)} onClick={() => toggle(v)} />)}
        </div>
        {errors.vibe_tags && <p role="alert" className="text-sm text-danger">{errors.vibe_tags.message}</p>}
      </section>

      <Textarea
        label="What should guests expect?"
        maxLength={1000}
        rows={6}
        hint={`${length}/100 characters minimum before you can submit`}
        error={errors.description?.message}
        {...register("description")}
      />
      <Input label="Playlist link (optional)" type="url" inputMode="url" placeholder="https://open.spotify.com/…" error={errors.playlist_url?.message} {...register("playlist_url")} />

      <section className="space-y-3">
        <h2 className="text-xl">Photos <span className="text-sm text-muted">({party.photos.length}/8)</span></h2>
        <p className="text-sm text-muted">Real photos of the space or past parties. No stock images. The first photo is the cover.</p>
        <ul className="grid grid-cols-3 gap-2">
          {party.photos.map((p, i) => (
            <li key={p.id} className="space-y-1">
              <div className="relative">
                <img src={`${API_URL}${p.url}`} alt="" className="aspect-square w-full rounded-xl border border-border object-cover" />
                <button type="button" aria-label="Remove photo" onClick={() => remove.mutate(p.id)} className="absolute right-1 top-1 h-8 w-8 rounded-full bg-surface text-text">×</button>
              </div>
              <div className="flex justify-between">
                <button type="button" aria-label="Move earlier" disabled={i === 0 || reorder.isPending} onClick={() => move(i, -1)} className="h-9 w-9 rounded-lg border border-border disabled:opacity-30">←</button>
                <button type="button" aria-label="Move later" disabled={i === party.photos.length - 1 || reorder.isPending} onClick={() => move(i, 1)} className="h-9 w-9 rounded-lg border border-border disabled:opacity-30">→</button>
              </div>
            </li>
          ))}
        </ul>
        <label className="inline-flex h-12 cursor-pointer items-center rounded-xl border border-border bg-surface px-5">
          {upload.isPending ? "Uploading…" : "Add photos"}
          <input type="file" multiple accept="image/jpeg,image/png,image/webp" className="sr-only" onChange={(e) => { const files = Array.from(e.target.files ?? []); e.target.value = ""; if (files.length) upload.mutate(files); }} />
        </label>
        {photoError && <p role="alert" className="text-sm text-danger">{photoError}</p>}
        {problems.filter((p) => p.field === "photos").map((p) => <p key={p.field} role="alert" className="text-sm text-danger">{p.message}</p>)}
      </section>

      {errors.root && <p role="alert" className="text-sm text-danger">{errors.root.message}</p>}
      <StepFooter onBack={() => goTo(1)} problems={problems} loading={isSubmitting} saveState={saved} />
    </form>
  );
}
