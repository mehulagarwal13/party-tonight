import { PartyPopper, ShieldCheck, Ticket, Users } from "lucide-react";
import type { ReactNode } from "react";
import { useT } from "../../../i18n";

const POINTS = [
  [ShieldCheck, "Everyone is verified", "ID and phone checked before anyone can book or host."],
  [Users, "Small, real gatherings", "House parties, rooftops and game nights, 5 to 150 people."],
  [Ticket, "Your seat is safe", "Pay securely, get a QR ticket, money held until the party."],
] as const;

/** Sign in and sign up: a warm brand panel beside the form on desktop, just the form on phones. */
export function AuthShell({ title, subtitle, children }: { title: string; subtitle?: string; children: ReactNode }) {
  const t = useT();
  return (
    <section className="mx-auto grid max-w-5xl items-stretch gap-8 py-6 md:grid-cols-2 md:py-12">
      <aside className="relative hidden overflow-hidden rounded-[32px] bg-primary p-10 text-on-primary shadow-lift md:block">
        <div aria-hidden className="absolute -right-20 -top-20 size-72 rounded-full bg-[radial-gradient(circle,rgba(255,200,140,0.55),transparent_70%)] blur-2xl" />
        <div aria-hidden className="absolute -bottom-24 -left-16 size-80 rounded-full bg-[radial-gradient(circle,rgba(170,140,255,0.35),transparent_70%)] blur-2xl" />
        <div className="relative flex h-full flex-col justify-between gap-10">
          <div className="flex items-center gap-2 font-serif text-2xl"><PartyPopper aria-hidden className="size-6" />Project Party</div>
          <div className="space-y-8">
            <p className="font-serif text-4xl leading-[1.1] [text-wrap:balance]">{t("auth.panelTitle")}</p>
            <ul className="space-y-5">
              {POINTS.map(([Icon, head, text]) => (
                <li key={head} className="flex gap-4">
                  <span aria-hidden className="grid size-10 shrink-0 place-items-center rounded-xl bg-white/10"><Icon className="size-5" /></span>
                  <span className="leading-snug"><span className="block font-medium">{head}</span><span className="text-sm text-on-primary/70">{text}</span></span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </aside>
      <div className="mx-auto w-full max-w-md space-y-6 self-center">
        <div className="space-y-1.5">
          <h1 className="text-4xl leading-tight">{title}</h1>
          {subtitle && <p className="text-muted">{subtitle}</p>}
        </div>
        {children}
      </div>
    </section>
  );
}
