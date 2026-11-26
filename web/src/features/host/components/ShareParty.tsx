import { useState } from "react";
import { Button } from "../../../components/ui/Button";

const API_URL = import.meta.env.VITE_API_URL ?? "";

/** Share the party link with the phone's share sheet, or copy it where that is not available. */
export function ShareParty({ slug, title }: { slug: string; title: string }) {
  const [message, setMessage] = useState<string | null>(null);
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
      <a href={`${API_URL}/api/v1/parties/${slug}/story.png`} download={`${slug}.png`} className="flex h-12 items-center justify-center rounded-xl border border-border bg-surface text-base font-medium">
        Download story image
      </a>
      {message && <p role="status" className="text-center text-sm text-muted">{message}</p>}
    </div>
  );
}
