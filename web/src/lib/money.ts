// Money is integer paise everywhere; rupees exist only in what people type and read.
export const rupeesToPaise = (rupees: number): number => Math.round(rupees * 100);

export function formatPrice(paise: number): string {
  if (paise === 0) return "Free";
  const rupees = paise / 100;
  return `₹${rupees.toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;
}
