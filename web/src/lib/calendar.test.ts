import { describe, expect, it } from "vitest";
import { icsFor, mapsLink } from "./calendar";

describe("calendar", () => {
  it("writes a valid event with escaped text and a reminder", () => {
    const ics = icsFor({ id: "b1", title: "Lo-fi, games; night", start: "2026-12-05T14:30:00Z", end: "2026-12-05T18:30:00Z", where: "12 Lane, Hauz Khas" });
    expect(ics).toContain("DTSTART:20261205T143000Z");
    expect(ics).toContain("DTEND:20261205T183000Z");
    expect(ics).toContain("SUMMARY:Lo-fi" + String.fromCharCode(92) + ", games" + String.fromCharCode(92) + "; night");
    expect(ics).toContain("LOCATION:12 Lane" + String.fromCharCode(92) + ", Hauz Khas");
    expect(ics).toContain("TRIGGER:-PT2H");
    expect(ics.startsWith("BEGIN:VCALENDAR")).toBe(true);
    expect(ics.split("\r\n").at(-1)).toBe("END:VCALENDAR");
  });
  it("links to a maps search that encodes the address", () => {
    expect(mapsLink("12 Lane & Co")).toBe("https://www.google.com/maps/search/?api=1&query=12%20Lane%20%26%20Co");
  });
});
