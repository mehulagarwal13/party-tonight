import { describe, expect, it } from "vitest";
import { bestFor, endsIn, estimate, hms, matchesParty, type Offer } from "./format";

const base = {
  id: "o1", title: "t", subtitle: "", headline: "x", kind: "flat", value: 5000, max_discount_paise: null, min_ticket_paise: 0,
  badge_text: "", flash: false, priority: 0, starts_at: "", ends_at: "", seconds_left: 100, scope: "all", party_ids: [], host_ids: [],
  host_usernames: [], area: null, first_booking_only: false,
} as Offer;
const party = { id: "p1", area_label: "Hauz Khas, South Delhi", host: { username: "asha" }, price_from_paise: 50000 };

describe("estimate", () => {
  it("takes a flat amount, a capped percentage, and never more than the booking", () => {
    expect(estimate(base, 50000)).toBe(5000);
    expect(estimate({ ...base, value: 90000 }, 50000)).toBe(50000);
    expect(estimate({ ...base, kind: "percent", value: 20, max_discount_paise: 5000 }, 50000)).toBe(5000);
    expect(estimate({ ...base, kind: "percent", value: 20 }, 50000)).toBe(10000);
  });
  it("is held to the platform ceiling and honours the minimum", () => {
    expect(estimate({ ...base, kind: "percent", value: 100 }, 1_000_000)).toBe(200_000);
    expect(estimate({ ...base, min_ticket_paise: 60000 }, 50000)).toBe(0);
    expect(estimate(base, 0)).toBe(0);
  });
});

describe("matching", () => {
  it("matches by scope", () => {
    expect(matchesParty(base, party)).toBe(true);
    expect(matchesParty({ ...base, scope: "parties", party_ids: ["p1"] }, party)).toBe(true);
    expect(matchesParty({ ...base, scope: "parties", party_ids: ["p2"] }, party)).toBe(false);
    expect(matchesParty({ ...base, scope: "hosts", host_usernames: ["asha"] }, party)).toBe(true);
    expect(matchesParty({ ...base, scope: "hosts", host_usernames: ["ben"] }, party)).toBe(false);
    expect(matchesParty({ ...base, scope: "area", area: "hauz khas" }, party)).toBe(true);
    expect(matchesParty({ ...base, scope: "area", area: "bandra" }, party)).toBe(false);
  });
  it("picks the offer that saves most", () => {
    const small = { ...base, id: "a", value: 1000 };
    const big = { ...base, id: "b", value: 4000 };
    expect(bestFor([small, big], party)?.offer.id).toBe("b");
    expect(bestFor([{ ...base, scope: "area", area: "bandra" }], party)).toBeNull();
  });
});

describe("clock", () => {
  it("reads like a flash-sale timer", () => {
    expect(hms(2 * 3600 + 14 * 60 + 10)).toBe("02:14:10");
    expect(hms(-5)).toBe("00:00:00");
    expect(endsIn(3 * 86400 + 4 * 3600)).toBe("3d 4h");
    expect(endsIn(59)).toBe("00:00:59");
  });
});
