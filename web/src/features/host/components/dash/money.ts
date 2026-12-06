import { formatPrice } from "../../../../lib/money";

/** Rupees for a dashboard number: zero reads "₹0", not "Free". */
export const rupees = (paise: number): string => (paise === 0 ? "₹0" : formatPrice(paise));

/** A short money label for a chart bar: ₹850, ₹1.2k, ₹12k, ₹1.4L. */
export function compactRupees(paise: number): string {
  const r = Math.round(paise / 100);
  if (r >= 100_000) return `₹${(r / 100_000).toFixed(r >= 1_000_000 ? 0 : 1).replace(/\.0$/, "")}L`;
  if (r >= 1_000) return `₹${(r / 1_000).toFixed(r >= 10_000 ? 0 : 1).replace(/\.0$/, "")}k`;
  return `₹${r}`;
}
