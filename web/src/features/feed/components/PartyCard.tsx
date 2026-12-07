import { BadgeCheck, MapPin, Star } from "lucide-react";
import { Link } from "react-router-dom";
import { Avatar } from "../../../components/ui/Avatar";
import { dateBadge, formatTime } from "../../../lib/datetime";
import { formatPrice } from "../../../lib/money";
import { vibeLabel } from "../../../lib/vibes";
import type { FeedItem } from "../../../lib/types";
import { SaveButton } from "../../saved/components/SaveButton";
import { OfferBadge } from "../../offers/components/OfferBadge";
import { useI18n, useT } from "../../../i18n";
import { untilText, useNow } from "../../../lib/useNow";
import { cardPhotos, seatsInfo, seatsText } from "../format";
import { PhotoStrip } from "./PhotoStrip";
import { SuperhostBadge } from "../../../components/ui/SuperhostBadge";

// A poster: the photo carries the card, the details sit on it, the host's face and the price below.
export function PartyCard({ party, index = 0 }: { party: FeedItem; index?: number }) {
  const t = useT();
  const seats = seatsInfo(party.seats_left, party.capacity);
  const { lang } = useI18n();
  const now = useNow(60_000);
  const soon = untilText(party.start_at, now);
  const started = !soon && new Date(party.end_at).getTime() > now; // under way right now
  const going = party.capacity - party.seats_left;
  const showStatus = started || (soon !== null && !soon.includes("d")); // "starts in 45m" only when it is today
  const day = dateBadge(party.start_at, lang === "hi" ? "hi-IN" : "en-IN");
  return (
    <Link
      to={`/p/${party.slug}`}
      style={{ animationDelay: `${Math.min(index, 8) * 60}ms` }}
      className="group block animate-fade-up overflow-hidden rounded-[28px] bg-surface shadow-soft ring-1 ring-border/60 transition duration-300 hover:-translate-y-1 hover:shadow-lift active:scale-[0.97]"
    >
      <div className="relative aspect-[4/5] overflow-hidden bg-border sm:aspect-[5/4] lg:aspect-[4/5]">
        <PhotoStrip photos={cardPhotos(party)} />
        <div aria-hidden className="pointer-events-none absolute inset-0 bg-gradient-to-t from-black/80 via-black/15 to-black/10" />

        <div className="absolute left-4 top-4 grid min-w-14 place-items-center rounded-2xl bg-white/90 px-3 py-1.5 text-center leading-none text-black shadow-soft backdrop-blur">
          <span className="text-[10px] font-semibold uppercase tracking-wider text-black/60">{day.dow}</span>
          <span className="font-serif text-2xl">{day.day}</span>
          <span className="text-[10px] font-semibold uppercase tracking-wider text-black/60">{day.mon}</span>
        </div>

        <span
          className={`absolute right-4 top-4 inline-flex items-center gap-1 rounded-full px-3 py-1.5 text-xs font-semibold shadow-soft backdrop-blur ${
            seats.tone === "none" ? "bg-black/70 text-white" : seats.tone === "few" ? "rotate-2 bg-accent text-on-accent" : "bg-white/90 text-black"
          }`}
        >
          {seats.tone === "few" && <span aria-hidden>🔥</span>}
          {seatsText(t, party.seats_left, party.capacity)}
        </span>

        <SaveButton partyId={party.id} className="absolute right-4 top-16" />
        <OfferBadge party={party} className="absolute left-4 top-[6.25rem]" />

        <div className="pointer-events-none absolute inset-x-0 bottom-0 space-y-2 p-5 pb-7 text-white">
          {showStatus && (
            <span className="inline-flex items-center gap-1.5 rounded-full bg-sun px-3 py-1 text-xs font-bold text-black">
              <span aria-hidden className="size-1.5 animate-pulse rounded-full bg-black" />
              {started ? t("card.live") : t("card.startsIn", { time: soon ?? "" })} · {going > 0 ? t("card.going", { n: going }) : t("card.first")}
            </span>
          )}
          <div className="flex flex-wrap gap-1.5">
            {party.vibe_tags.slice(0, 3).map((v) => (
              <span key={v} className="rounded-full bg-white/20 px-2.5 py-0.5 text-xs font-medium capitalize backdrop-blur">{vibeLabel(v)}</span>
            ))}
          </div>
          <h2 className="font-serif text-2xl leading-tight [text-wrap:balance]">{party.title}</h2>
          <p className="flex items-center gap-1.5 text-sm text-white/85">
            <MapPin aria-hidden className="size-3.5 shrink-0" />
            <span className="truncate">{party.area_label ?? "Delhi"} · {formatTime(party.start_at)}{party.distance_km ? ` · ${party.distance_km} km` : ""}</span>
          </p>
        </div>
      </div>

      <div className="flex items-center justify-between gap-3 p-4">
        <div className="flex min-w-0 items-center gap-3">
          <Avatar url={party.host.photo_url} name={party.host.first_name} size={40} />
          <div className="min-w-0 leading-tight">
            <p className="flex items-center gap-1 truncate text-sm font-medium">
              {party.host.first_name}
              {party.host.verified && <BadgeCheck aria-label={t("card.verifiedHost")} className="size-4 shrink-0 fill-success text-surface" />}
              {party.host.superhost && <SuperhostBadge small />}
            </p>
            <p className="flex items-center gap-1 text-xs text-muted">
              {party.host.rating_count > 0 ? (
                <><Star aria-hidden className="size-3 fill-current" />{party.host.rating_avg.toFixed(1)} · {t("card.reviews", { n: party.host.rating_count })}</>
              ) : t("card.newHost")}
            </p>
          </div>
        </div>
        <div className="shrink-0 text-right leading-tight">
          <p className="font-serif text-xl">{party.price_from_paise === 0 ? t("card.free") : formatPrice(party.price_from_paise)}</p>
          {party.price_from_paise > 0 && <p className="text-[11px] text-muted">{t("card.fee")}</p>}
        </div>
      </div>
    </Link>
  );
}
