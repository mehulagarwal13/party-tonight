import { Star } from "lucide-react";

/** Five stars, filled to the rating. Decorative: the number beside it is what screen readers get. */
export function Stars({ value, size = 16 }: { value: number; size?: number }) {
  return (
    <span aria-hidden className="inline-flex gap-0.5">
      {[1, 2, 3, 4, 5].map((n) => (
        <Star key={n} width={size} height={size} className={n <= Math.round(value) ? "fill-warning text-warning" : "text-border-strong/50"} />
      ))}
    </span>
  );
}
