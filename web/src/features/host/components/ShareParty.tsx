import { useState } from "react";
import { Button } from "../../../components/ui/Button";
import { FilterChip } from "../../../components/ui/FilterChip";

const API_URL = import.meta.env.VITE_API_URL ?? "";
const STYLES = [["classic", "Classic"], ["violet", "Violet"], ["night", "Night"]] as const;

/** Share the party link with the phone's share sheet, or copy it where that is not available. */
export function ShareParty({ slug, title }: { slug: string; title: string }) {
  const [message, setMessage] = useState<string | null>(null);
  const [style, setStyle] = useState<(typeof STYLES)[number][0]>("violet");
  const link = `${window.location.origin}/p/${slug}`;

  async function share() {
    try {
      if (navigator.share) {
        await navigator.share({ title, text: `Join me at ${title}`, url: link });
      } else {
        await navigator.clipboard.writeText(link);
        setMessage("Link copied");
      }
    } catch (e) {
      if ((e as { name?: string }).name !== "AbortError") setMessage("Could not share. Copy the link from the address bar of the party page.");
    }
  }

  return (
    <div className="space-y-2">
      <Button full onClick={() => void share()}>Share this party</Button>
      <a href={`https://wa.me/?text=${encodeURIComponent(`Join me at ${title}: ${link}`)}`} target="_blank" rel="noopener noreferrer" className="flex h-12 items-center justify-center rounded-xl bg-[#25D366] text-base font-semibold text-white">
        Share on WhatsApp
      </a>
      <div role="group" aria-label="Story style" className="flex flex-wrap items-center gap-2">
        <span className="text-sm text-muted">Story style</span>
        {STYLES.map(([value, label]) => <FilterChip key={value} label={label} active={style === value} onClick={() => setStyle(value)} />)}
      </div>
      <a href={`${API_URL}/api/v1/parties/${slug}/story.png?style=${style}`} download={`${slug}-${style}.png`} className="flex h-12 items-center justify-center rounded-xl border border-border bg-surface text-base font-medium">
        Download story image
      </a>
      {message && <p role="status" className="text-center text-sm text-muted">{message}</p>}
    </div>
  );
}
