import { Link } from "react-router-dom";
import { Avatar } from "../../../components/ui/Avatar";
import { Chip } from "../../../components/ui/Chip";
import { formatDateTime } from "../../../lib/datetime";
import { formatPrice } from "../../../lib/money";
import type { FeedItem } from "../../../lib/types";
import { seatsInfo } from "../format";

const API_URL = import.meta.env.VITE_API_URL ?? "";
const TONE = { ok: "text-muted", few: "text-warning", none: "text-danger" };

// Photo edge to edge, all text below it (never on top of a photo), host's face on every card.
export function PartyCard({ party }: { party: FeedItem }) {
  const seats = seatsInfo(party.seats_left, party.capacity);
  return (
    <Link to={`/p/${party.slug}`} className="block overflow-hidden rounded-2xl border border-border bg-surface">
      {party.cover_url ? (
        <img src={`${API_URL}${party.cover_url}`} alt="" loading="lazy" className="aspect-[4/3] w-full object-cover" />
      ) : (
        <div aria-hidden className="aspect-[4/3] w-full bg-border" />
      )}
      <div className="space-y-2.5 p-4">
        <div className="flex flex-wrap gap-1.5">
          {party.vibe_tags.slice(0, 3).map((v) => <Chip key={v}>{v}</Chip>)}
        </div>
        <h2 className="font-serif text-xl leading-snug">{party.title}</h2>
        <p className="text-sm text-muted">{formatDateTime(party.start_at)}{party.area_label ? ` · ${party.area_label}` : ""}</p>
        <div className="flex items-center justify-between">
          <p className="font-medium">{party.price_from_paise === 0 ? "Free" : `From ${formatPrice(party.price_from_paise)} + fee`}</p>
          <p className={`text-sm ${TONE[seats.tone]}`}>{seats.text}</p>
        </div>
        <div className="h-1.5 overflow-hidden rounded-full bg-border" role="presentation">
          <div className="h-full rounded-full bg-primary" style={{ width: `${seats.filled}%` }} />
        </div>
        <div className="flex items-center gap-2 border-t border-border pt-2.5">
          <Avatar url={party.host.photo_url} name={party.host.first_name} size={28} />
          <span className="text-sm">Hosted by {party.host.first_name}</span>
          {party.host.rating_count > 0 && <span className="text-sm text-muted">★ {party.host.rating_avg.toFixed(1)}</span>}
        </div>
      </div>
    </Link>
  );
}
