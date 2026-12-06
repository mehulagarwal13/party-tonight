import { BookOpenCheck, Ban, FileSignature, LifeBuoy, PartyPopper, Ticket, UserCheck, Users, type LucideIcon } from "lucide-react";
import { Link } from "react-router-dom";
import { useAuth } from "../../../app/auth";
import { useT } from "../../../i18n";
import type { Key } from "../../../i18n/en";
import { OfferStrip } from "../../offers/components/OfferStrip";
import { AlertsCard, Greeting, NextParty, ReferralCard } from "../components/cards";
import { FollowedRail, PastParties, SavedRail } from "../components/rails";
import { PartyPass, PointsCard, QuestList, Slot } from "../Optional";

const SHORTCUTS: [LucideIcon, Key, string][] = [
  [Ticket, "hub.tickets", "/tickets"],
  [FileSignature, "hub.agreements", "/me/agreements"],
  [LifeBuoy, "hub.help", "/help/messages"],
  [UserCheck, "hub.followingLink", "/following"],
  [Users, "hub.helping", "/helping"],
  [Ban, "hub.blocked", "/blocked"],
];

/** The personal hub every signed-in person lands on from the Profile tab. */
export function HubPage() {
  const { user } = useAuth();
  const t = useT();
  if (!user) return null;
  return (
    <section className="space-y-6 py-2 md:space-y-8">
      <Greeting user={user} />
      <NextParty />
      <Slot of={PartyPass} height="h-44" />
      <Slot of={PointsCard} height="h-40" />
      <Slot of={QuestList} height="h-56" />
      <OfferStrip />
      <ReferralCard />
      <SavedRail />
      <FollowedRail />
      <PastParties />
      <AlertsCard />

      <Link to="/host" className="press flex items-center gap-4 rounded-3xl bg-primary p-5 text-on-primary shadow-lift">
        <span aria-hidden className="grid size-12 shrink-0 place-items-center rounded-2xl bg-accent text-on-accent"><PartyPopper className="size-6" /></span>
        <span className="min-w-0 flex-1 leading-tight">
          <span className="block font-serif text-xl">{user.is_host ? t("hub.host.title") : t("hub.host.become")}</span>
          <span className="block text-sm opacity-75">{user.is_host ? t("hub.host.text") : t("hub.host.becomeText")}</span>
        </span>
        <span className="rounded-full bg-on-primary/15 px-4 py-2 text-sm font-semibold">{t("hub.host.open")}</span>
      </Link>

      <section aria-label={t("hub.shortcuts")} className="space-y-3">
        <h2 className="text-2xl">{t("hub.shortcuts")}</h2>
        <ul className="grid grid-cols-2 gap-2.5">
          {SHORTCUTS.map(([Icon, key, to]) => (
            <li key={to}>
              <Link to={to} className="press flex min-h-14 items-center gap-3 rounded-2xl bg-surface p-3 text-sm font-medium shadow-soft ring-1 ring-border/60">
                <Icon aria-hidden className="size-5 shrink-0 text-muted" />
                <span className="leading-tight">{t(key)}</span>
              </Link>
            </li>
          ))}
          <li>
            <Link to="/me/edit" className="press flex min-h-14 items-center gap-3 rounded-2xl bg-surface p-3 text-sm font-medium shadow-soft ring-1 ring-border/60">
              <BookOpenCheck aria-hidden className="size-5 shrink-0 text-muted" />
              <span className="leading-tight">{t("hub.editProfile")}</span>
            </Link>
          </li>
        </ul>
      </section>
    </section>
  );
}
