import type { PartyOut } from "../../lib/types";
import { MIN_AGE_FOR } from "./options";

export type Problem = { field: string; label: string; message: string };

const DESCRIPTION_MIN = 100;
const DESCRIPTION_MAX = 1000;

/**
 * What is still missing on one step of the listing editor. It mirrors the server's own check
 * (services/parties.validate_listing), so the host is stopped at the step instead of finding out
 * on the last page. Read from the SAVED listing, so it is always what the server will see.
 */
export function stepProblems(step: number, p: PartyOut, now: Date = new Date()): Problem[] {
  const out: Problem[] = [];
  const need = (field: string, label: string, message: string) => out.push({ field, label, message });
  const blank = (v: string | null | undefined) => !v || !v.trim();

  if (step === 1) {
    if (blank(p.title)) need("title", "Party name", "Give your party a name");
    if (!p.type) need("type", "Party type", "Choose a party type");
    if (!p.start_at) need("start_at", "Starts", "Choose a start time");
    else if (new Date(p.start_at) <= now) need("start_at", "Starts", "The start time must be in the future");
    if (!p.end_at) need("end_at", "Ends", "Choose an end time");
    else if (p.start_at && new Date(p.end_at) <= new Date(p.start_at)) need("end_at", "Ends", "The end must be after the start");
  }
  if (step === 2) {
    const tags = p.vibe_tags?.length ?? 0;
    if (tags < 1 || tags > 5) need("vibe_tags", "Vibes", "Choose 1 to 5 vibes");
    const length = (p.description ?? "").trim().length;
    if (length < DESCRIPTION_MIN || length > DESCRIPTION_MAX) {
      need("description", "Description", length < DESCRIPTION_MIN ? `Describe your party in at least ${DESCRIPTION_MIN} characters (${length} so far)` : `At most ${DESCRIPTION_MAX} characters`);
    }
    if (p.photos.length === 0) need("photos", "Photos", "Add at least one photo");
  }
  if (step === 3) {
    if (!p.venue_type) need("venue_type", "Venue type", "Choose a venue type");
    if (blank(p.area_label)) need("area_label", "Area", "Enter the area, e.g. Hauz Khas, South Delhi");
    if (blank(p.full_address)) need("full_address", "Address", "Enter the full address");
  }
  if (step === 4) {
    if (!p.capacity) need("capacity", "Guests", "Enter how many guests");
    if (p.tiers.length === 0) need("tiers", "Tickets", "Add at least one ticket type (it can be free)");
    else if (p.capacity && p.tiers.reduce((n, t) => n + t.quantity, 0) > p.capacity) need("tiers", "Tickets", "Ticket quantities add up to more than the number of guests");
  }
  if (step === 5) {
    const needed = MIN_AGE_FOR[p.alcohol_policy] ?? 18;
    if (p.min_age < needed) need("min_age", "Minimum age", `The minimum age must be at least ${needed} for this alcohol policy`);
  }
  return out;
}

/** The first step with something missing (1 to 5), or 6 (Confirm) when everything is filled in. */
export function firstIncompleteStep(p: PartyOut | undefined, now: Date = new Date()): number {
  if (!p) return 1;
  for (let step = 1; step <= 5; step++) if (stepProblems(step, p, now).length) return step;
  return 6;
}
