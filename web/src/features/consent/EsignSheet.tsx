import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { X } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";
import { useAuth } from "../../app/auth";
import { Button } from "../../components/ui/Button";
import { Input } from "../../components/ui/Input";
import { Skeleton } from "../../components/ui/Skeleton";
import { api, ApiError } from "../../lib/api";
import type { ConsentDocument, ConsentKind } from "./types";
import { useModalFocus } from "../../components/ui/useModalFocus";

type Props = { kind: ConsentKind; partyId: string | null; onSigned: () => void; onClose: () => void };

/**
 * Read, tick, type your name, sign. A full-height sheet on phones (the document scrolls, the
 * "I agree and sign" button stays at the bottom) and a tall card on wide screens. The words come
 * from the server, and the hash of what was shown is sent back with the signature.
 */
export function EsignSheet({ kind, partyId, onSigned, onClose }: Props) {
  const { user } = useAuth();
  const qc = useQueryClient();
  const titleId = useId();
  const doc = useQuery({
    queryKey: ["consent-doc", kind, partyId],
    queryFn: () => api<ConsentDocument>(`/legal/documents/${kind}${partyId ? `?party_id=${partyId}` : ""}`),
    gcTime: 0,
    staleTime: 0,
    retry: false,
  });
  const [ticks, setTicks] = useState<Record<string, boolean>>({});
  const [choices, setChoices] = useState<Record<string, string>>({});
  const [name, setName] = useState("");
  const [progress, setProgress] = useState(0);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [message, setMessage] = useState<string | null>(null);
  const dialog = useRef<HTMLDivElement>(null);
  useModalFocus(dialog); // keyboard and screen-reader users land in the agreement and stay in it

  useEffect(() => {
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const key = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", key);
    return () => {
      document.body.style.overflow = prev;
      window.removeEventListener("keydown", key);
    };
  }, [onClose]);

  const measure = (el: HTMLElement) => {
    const room = el.scrollHeight - el.clientHeight;
    setProgress((was) => Math.max(was, room <= 8 ? 1 : Math.min(1, el.scrollTop / room))); // scrolling back up to re-read keeps it read
  };

  const sign = useMutation({
    mutationFn: (d: ConsentDocument) =>
      api("/consents", {
        method: "POST",
        body: JSON.stringify({ kind, party_id: partyId, version: d.version, text_sha256: d.sha256, signed_name: name, acknowledged: ticks, choices }),
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["consents"] });
      onSigned();
    },
    onError: (e) => {
      if (!(e instanceof ApiError)) return setMessage("Could not sign. Check your connection and try again.");
      setErrors(e.fields ?? {});
      setMessage(e.message);
      if (e.code === "stale_document") {
        setTicks({});
        setProgress(0);
        void doc.refetch();
      }
    },
  });

  const d = doc.data;
  const checks = d?.fields.filter((f) => f.type === "check") ?? [];
  const picks = d?.fields.filter((f) => f.type === "choice") ?? [];
  const allTicked = checks.every((f) => ticks[f.key]) && picks.every((f) => choices[f.key]);
  const read = progress >= 0.97;
  const ready = !!d && read && allTicked && name.trim().length > 1;
  const hint = !d ? "" : !read ? "Scroll to the end to continue." : !allTicked ? "Tick every box and make your choices." : name.trim().length < 2 ? "Type your full name to sign." : "";

  return (
    <div className="fixed inset-0 z-[70] flex items-end justify-center md:items-center">
      <div aria-hidden onClick={onClose} className="absolute inset-0 animate-backdrop bg-black/50 backdrop-blur-[2px]" />
      <div ref={dialog} tabIndex={-1} role="dialog" aria-modal="true" aria-labelledby={titleId} className="relative outline-none flex h-dvh w-full max-w-lg animate-sheet flex-col bg-surface shadow-lift md:h-[90dvh] md:rounded-[28px]">
        <header className="shrink-0 border-b border-border px-4 pb-3 pt-[max(0.75rem,env(safe-area-inset-top))] md:pt-4">
          <div className="flex items-center justify-between gap-3">
            <h2 id={titleId} className="font-serif text-xl leading-tight">{d?.title ?? "Agreement"}</h2>
            <button type="button" onClick={onClose} aria-label="Close" className="grid size-11 shrink-0 place-items-center rounded-full bg-border/50"><X aria-hidden className="size-5" /></button>
          </div>
          <div role="progressbar" aria-label="How much you have read" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(progress * 100)} className="mt-2 h-1.5 overflow-hidden rounded-full bg-border">
            <div className="h-full rounded-full bg-accent transition-[width] duration-150" style={{ width: `${Math.round(progress * 100)}%` }} />
          </div>
        </header>

        <div
          className="min-h-0 flex-1 space-y-5 overflow-y-auto overscroll-contain px-4 py-4"
          onScroll={(e) => measure(e.currentTarget)}
          ref={(el) => { if (el && d) queueMicrotask(() => measure(el)); }}
        >
          {doc.isPending && <div className="space-y-3" aria-busy="true"><Skeleton className="h-6 w-2/3" /><Skeleton className="h-24" /><Skeleton className="h-24" /><Skeleton className="h-24" /></div>}
          {doc.isError && (
            <p role="alert" className="py-8 text-center text-danger">
              {doc.error instanceof ApiError ? doc.error.message : "Could not load the document."} <button className="underline" onClick={() => void doc.refetch()}>Try again</button>
            </p>
          )}
          {d && (
            <>
              <p role="note" className="rounded-xl border border-warning p-3 text-sm text-warning">This is an agreement you sign with a typed name. Read it all: it is kept as your record.</p>
              {d.sections.map((s, i) => (
                <section key={s.heading} className="space-y-1">
                  <h3 className="font-serif text-lg">{i + 1}. {s.heading}</h3>
                  <p className="text-[15px] leading-relaxed">{s.body}</p>
                </section>
              ))}
              <fieldset className="space-y-3 border-t border-border pt-4">
                <legend className="font-serif text-lg">Please confirm</legend>
                {checks.map((f) => (
                  <div key={f.key}>
                    <label className="flex min-h-11 items-start gap-3">
                      <input type="checkbox" className="mt-0.5 size-6 shrink-0 accent-[var(--primary)]" checked={!!ticks[f.key]} onChange={(e) => setTicks({ ...ticks, [f.key]: e.target.checked })} />
                      <span className="text-[15px]">{f.label}</span>
                    </label>
                    {errors[f.key] && <p role="alert" className="ml-9 text-sm text-danger">{errors[f.key]}</p>}
                  </div>
                ))}
                {picks.map((f) => (
                  <div key={f.key} role="radiogroup" aria-label={f.label} className="space-y-1">
                    <p className="text-sm font-medium">{f.label}</p>
                    {f.options.map((o) => (
                      <label key={o.value} className="flex min-h-11 items-center gap-3">
                        <input type="radio" name={f.key} className="size-5 shrink-0 accent-[var(--primary)]" checked={choices[f.key] === o.value} onChange={() => setChoices({ ...choices, [f.key]: o.value })} />
                        <span className="text-[15px]">{o.label}</span>
                      </label>
                    ))}
                    {errors[f.key] && <p role="alert" className="text-sm text-danger">{errors[f.key]}</p>}
                  </div>
                ))}
                {d.fields.filter((f) => f.type === "text").map((f) => (
                  <Input key={f.key} label={f.label} maxLength={120} value={choices[f.key] ?? ""} onChange={(e) => setChoices({ ...choices, [f.key]: e.target.value })} />
                ))}
              </fieldset>
              <Input label="Type your full name to sign" autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} error={errors.signed_name} placeholder={user?.full_name} />
              <p className="text-xs text-muted">Your name, the time, your device and network address are saved with this agreement. You can find it again under My agreements.</p>
            </>
          )}
        </div>

        <footer className="shrink-0 space-y-2 border-t border-border bg-surface px-4 pt-3 pb-safe">
          <p role="status" aria-live="polite" className={`min-h-5 text-center text-sm ${message ? "text-danger" : "text-muted"}`}>{message ?? hint}</p>
          <Button full disabled={!ready} loading={sign.isPending} onClick={() => { if (d) { setErrors({}); setMessage(null); sign.mutate(d); } }}>I agree and sign</Button>
        </footer>
      </div>
    </div>
  );
}
