import type { HostHome } from "../../../../lib/types";
import { compactRupees, rupees } from "./money";

/** The last few parties as bars of what each earned. Plain SVG; the label spells every bar out for screen readers. */
export function Sparkbars({ bars }: { bars: HostHome["recent"] }) {
  if (bars.length === 0) return null;
  const max = Math.max(...bars.map((b) => b.net_paise), 1);
  const H = 56;
  const slots = Math.max(bars.length, 8); // few parties still get slim bars, newest on the right
  const slot = 100 / slots;
  const offset = (slots - bars.length) * slot;
  const label = `Earnings of your last ${bars.length} parties: ${bars.map((b) => `${b.title} ${rupees(b.net_paise)}`).join(", ")}`;
  return (
    <figure className="space-y-1.5">
      <svg role="img" aria-label={label} viewBox={`0 0 100 ${H}`} preserveAspectRatio="none" className="h-14 w-full overflow-visible">
        {bars.map((b, i) => {
          const h = Math.max(b.net_paise > 0 ? 4 : 1.5, (b.net_paise / max) * (H - 2));
          const last = i === bars.length - 1;
          return (
            <rect
              key={b.party_id}
              x={offset + i * slot + slot * 0.16}
              y={H - h}
              width={slot * 0.68}
              height={h}
              rx={1.6}
              className={`origin-bottom animate-bar ${last ? "fill-accent" : "fill-current opacity-35"}`}
              style={{ transformBox: "fill-box", animationDelay: `${i * 50}ms` }}
            >
              <title>{`${b.title}: ${rupees(b.net_paise)}`}</title>
            </rect>
          );
        })}
      </svg>
      <figcaption aria-hidden className="flex text-[10px] leading-tight opacity-60" style={{ paddingLeft: `${offset}%` }}>
        {bars.map((b, i) => (
          <span key={b.party_id} className="min-w-0 flex-1 truncate text-center">{i === bars.length - 1 || bars.length <= 5 ? compactRupees(b.net_paise) : ""}</span>
        ))}
      </figcaption>
    </figure>
  );
}
