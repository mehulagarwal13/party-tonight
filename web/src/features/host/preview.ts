import type { FeedItem, Me, PartyOut } from "../../lib/types";

/** Shapes a draft the way the feed shows it, so the host sees what guests will see. */
export function previewItem(party: PartyOut, host: Me): FeedItem {
  const cheapest = party.tiers.length ? Math.min(...party.tiers.map((t) => t.price_paise)) : 0;
  const left = party.tiers.reduce((n, t) => n + Math.max(0, t.quantity - t.sold - t.held), 0);
  return {
    id: party.id,
    slug: party.slug ?? "preview",
    title: party.title || "Your party",
    cover_url: party.photos[0]?.url ?? null,
    photos: party.photos.map((p) => p.url),
    area_label: party.area_label,
    start_at: party.start_at ?? new Date().toISOString(),
    end_at: party.end_at ?? new Date().toISOString(),
    vibe_tags: party.vibe_tags,
    price_from_paise: cheapest,
    seats_left: left,
    capacity: party.capacity ?? left,
    sold_out: party.tiers.length > 0 && left === 0,
    min_age: party.min_age,
    alcohol_policy: party.alcohol_policy,
    host: {
      username: host.username,
      first_name: host.full_name.split(" ")[0],
      photo_url: host.photo_url,
      rating_avg: host.rating_avg,
      rating_count: host.rating_count,
      verified: host.verification_status === "verified",
      member_since: null,
      superhost: false,
    },
  };
}
