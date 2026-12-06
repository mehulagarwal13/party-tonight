import type { Dashboard, PartySummary } from "../../../../lib/types";

/** A party row for the dashboard: the summary (photo, area) joined with the money numbers. */
export type DashboardRow = PartySummary & Pick<Dashboard["parties"][number], "gross_paise" | "expected_payout_paise">;

export function joinRows(summaries: PartySummary[], dash?: Dashboard): DashboardRow[] {
  const money = new Map((dash?.parties ?? []).map((d) => [d.id, d]));
  return summaries.map((s) => ({ ...s, gross_paise: money.get(s.id)?.gross_paise ?? 0, expected_payout_paise: money.get(s.id)?.expected_payout_paise ?? 0 }));
}
