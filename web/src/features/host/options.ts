export const TYPE_OPTIONS = [
  ["house_party", "House party"],
  ["rooftop", "Rooftop"],
  ["game_night", "Game night"],
  ["dinner", "Dinner"],
  ["music_jam", "Music / jam"],
  ["dance", "Dance"],
  ["other", "Other"],
] as const;

export const VENUE_OPTIONS = [
  ["own_home", "Own home"],
  ["rented_home", "Rented home"],
  ["terrace", "Terrace"],
  ["cafe_licensed", "Café / licensed venue"],
  ["farmhouse", "Farmhouse"],
] as const;

export const STATUS_LABEL: Record<string, string> = {
  draft: "Draft",
  in_review: "In review",
  live: "Live",
  rejected: "Needs changes",
  cancelled: "Cancelled",
  completed: "Completed",
};

// Which editor step each field lives on, so an error can send the host to the right place.
export const FIELD_STEP: Record<string, { step: number; label: string }> = {
  title: { step: 1, label: "Title" },
  type: { step: 1, label: "Party type" },
  start_at: { step: 1, label: "Start time" },
  end_at: { step: 1, label: "End time" },
  capacity: { step: 1, label: "Guests" },
  description: { step: 1, label: "Description" },
  venue_type: { step: 2, label: "Venue type" },
  area_label: { step: 2, label: "Area" },
  full_address: { step: 2, label: "Address" },
  tiers: { step: 3, label: "Tickets" },
  photos: { step: 3, label: "Photos" },
};
