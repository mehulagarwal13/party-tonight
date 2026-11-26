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

export const BOOKING_MODE_OPTIONS = [
  ["instant", "Instant: guests book and pay at once"],
  ["request", "Request: I approve each guest first"],
] as const;

export const GENDER_MODE_OPTIONS = [
  ["off", "No balance rules"],
  ["show_ratio", "Show the guest ratio"],
  ["cap_per_gender", "Cap guests per gender"],
] as const;

export const MIN_AGE_OPTIONS = [
  ["18", "18+"],
  ["21", "21+"],
  ["25", "25+"],
] as const;

export const ALCOHOL_OPTIONS = [
  ["none", "No alcohol"],
  ["byob", "BYOB (guests bring their own)"],
  ["licensed_venue", "Licensed venue"],
] as const;

export const FOOD_OPTIONS = [
  ["none", "No food"],
  ["snacks", "Snacks"],
  ["dinner", "Dinner included"],
] as const;

export const CANCELLATION_OPTIONS = [
  ["flexible", "Flexible"],
  ["moderate", "Moderate"],
  ["strict", "Strict"],
] as const;

export const RULE_SUGGESTIONS = ["No smoking indoors", "No plus-ones", "Quiet after 10 PM", "Shoes off at the door", "Be kind to everyone"];

/** Minimum age the rules require for each alcohol policy (mirrors the API's party_rules). */
export const MIN_AGE_FOR: Record<string, number> = { none: 18, byob: 21, licensed_venue: 25, served: 25 };

export const STATUS_LABEL: Record<string, string> = {
  draft: "Draft",
  in_review: "In review",
  live: "Live",
  rejected: "Needs changes",
  cancelled: "Cancelled",
  completed: "Completed",
};

export const STEP_NAMES = ["Basics", "Vibe", "Place", "Guests & tickets", "House rules", "Confirm"] as const;

// Which editor step each field lives on, so an error can send the host to the right place.
export const FIELD_STEP: Record<string, { step: number; label: string }> = {
  title: { step: 1, label: "Title" },
  type: { step: 1, label: "Party type" },
  start_at: { step: 1, label: "Start time" },
  end_at: { step: 1, label: "End time" },
  vibe_tags: { step: 2, label: "Vibes" },
  description: { step: 2, label: "Description" },
  photos: { step: 2, label: "Photos" },
  venue_type: { step: 3, label: "Venue type" },
  area_label: { step: 3, label: "Area" },
  full_address: { step: 3, label: "Address" },
  capacity: { step: 4, label: "Guests" },
  tiers: { step: 4, label: "Tickets" },
  min_age: { step: 5, label: "Minimum age" },
  alcohol_policy: { step: 5, label: "Alcohol" },
  declarations: { step: 6, label: "Declarations" },
};
