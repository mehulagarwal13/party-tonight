const pad = (n: number) => String(n).padStart(2, "0");

/** ISO (UTC) -> the value a <input type="datetime-local"> wants, in the user's own time zone. */
export function toLocalInput(iso: string | null | undefined): string {
  if (!iso) return "";
  const d = new Date(iso);
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/** The datetime-local value (user's time zone) -> ISO UTC for the API. */
export function fromLocalInput(value: string): string {
  return new Date(value).toISOString();
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "";
  return new Date(iso).toLocaleString("en-IN", { weekday: "short", day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
}

/** The calendar-tile parts of a date: SUN / 29 / NOV. */
export function dateBadge(iso: string | null | undefined, locale = "en-IN"): { dow: string; day: string; mon: string } {
  if (!iso) return { dow: "", day: "", mon: "" };
  const d = new Date(iso);
  return {
    dow: d.toLocaleString(locale, { weekday: "short" }),
    day: d.toLocaleString(locale, { day: "numeric" }),
    mon: d.toLocaleString(locale, { month: "short" }),
  };
}

export function formatTime(iso: string | null | undefined): string {
  if (!iso) return "";
  return new Date(iso).toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" });
}

/** "Today", "Tomorrow", "Sat 5 Dec": a friendly day label for grouping the feed. */
export function dayLabel(iso: string): string {
  const d = new Date(iso);
  const start = (x: Date) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
  const diff = Math.round((start(d) - start(new Date())) / 86_400_000);
  if (diff <= 0) return "Tonight";
  if (diff === 1) return "Tomorrow";
  return d.toLocaleString("en-IN", { weekday: "long", day: "numeric", month: "long" });
}
