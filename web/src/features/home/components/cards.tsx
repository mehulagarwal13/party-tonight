import { useQuery } from "@tanstack/react-query";
import { BadgeCheck, Bell, ChevronRight, Gift, MessageCircle, PartyPopper, Pencil, QrCode, ShieldAlert, Sparkles } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Avatar } from "../../../components/ui/Avatar";
import { CountUp } from "../../../components/ui/CountUp";
import { LoadError } from "../../../components/ui/LoadError";
import { useT } from "../../../i18n";
import { api } from "../../../lib/api";
import { dateBadge, formatDateTime } from "../../../lib/datetime";
import { useFlag } from "../../../lib/flags";
import { formatPrice } from "../../../lib/money";
import type { BookingOut, Me, NotificationPage, WalletOut } from "../../../lib/types";
import { untilText, useNow } from "../../../lib/useNow";

const API_URL = import.meta.env.VITE_API_URL ?? "";
const card = "rounded-3xl bg-surface p-5 shadow-soft ring-1 ring-border/60";

export function Greeting({ user }: { user: Me }) {
  const t = useT();
  const ok = user.verification_status === "verified" && user.phone_verified;
  return (
    <section className="flex items-center gap-4">
      <Link to="/me/edit" aria-label={t("hub.editProfile")} className="press relative shrink-0">
        <Avatar url={user.photo_url} name={user.full_name} size={72} />
        <span aria-hidden className="absolute -bottom-1 -right-1 grid size-7 place-items-center rounded-full bg-accent text-on-accent shadow-soft ring-2 ring-background"><Pencil className="size-3.5" /></span>
      </Link>
      <div className="min-w-0 flex-1 space-y-1.5">
        <h1 className="truncate text-3xl leading-none">{t("hub.hey", { name: user.full_name.split(" ")[0].toLowerCase() })}</h1>
        {ok ? (
          <p className="inline-flex items-center gap-1.5 rounded-full bg-lime px-3 py-1 text-xs font-semibold text-black"><BadgeCheck aria-hidden className="size-3.5" />{t("hub.verified")}</p>
        ) : (
          <Link to="/verify" className="press inline-flex min-h-11 items-center gap-1.5 rounded-full bg-sun px-3.5 text-xs font-semibold text-black"><ShieldAlert aria-hidden className="size-3.5" />{t("hub.notVerified")}</Link>
        )}
      </div>
    </section>
  );
}

/** The ticket stub for the next party: countdown and a one-tap way to the QR code. */
export function NextParty() {
  const t = useT();
  const now = useNow();
  const q = useQuery({ queryKey: ["my-bookings", "upcoming"], queryFn: () => api<BookingOut[]>("/me/bookings?scope=upcoming") });
  if (q.isPending) return <div className="h-52 animate-shimmer rounded-3xl bg-[length:200%_100%] bg-gradient-to-r from-border/70 via-border/25 to-border/70" aria-hidden />;
  if (q.isError) return <LoadError message="Could not load your tickets." onRetry={() => void q.refetch()} />;
  const list = q.data ?? [];
  const b = list.find((x) => x.status === "confirmed" || x.status === "checked_in") ?? list[0];
  if (!b) {
    return (
      <section className={`${card} space-y-3 text-center`} aria-label={t("hub.next.label")}>
        <PartyPopper aria-hidden className="mx-auto size-9 text-muted" />
        <p className="font-serif text-2xl">{t("hub.next.none")}</p>
        <p className="text-sm text-muted">{t("hub.next.noneText")}</p>
        <Link to="/" className="press inline-flex h-12 items-center rounded-2xl bg-accent px-6 font-semibold text-on-accent shadow-soft">{t("hub.next.find")}</Link>
      </section>
    );
  }
  const left = untilText(b.start_at, now);
  const d = dateBadge(b.start_at);
  const paid = b.status === "confirmed" || b.status === "checked_in";
  return (
    <section aria-label={t("hub.next.label")} className="relative overflow-hidden rounded-3xl bg-[#141311] text-[#f4eee3] shadow-lift">
      {b.cover_url && <img src={`${API_URL}${b.cover_url}`} alt="" width={390} height={208} className="absolute inset-0 size-full object-cover opacity-45" />}
      <div aria-hidden className="absolute inset-0 bg-gradient-to-t from-black/85 via-black/40 to-black/20" />
      <div className="relative space-y-4 p-5">
        <div className="flex items-start justify-between gap-3">
          <p className="text-xs font-semibold uppercase tracking-widest opacity-80">{t("hub.next.label")}</p>
          <span className="inline-flex items-center gap-1.5 rounded-full bg-sun px-3 py-1 text-xs font-bold text-black">
            {left ? <><span aria-hidden className="size-1.5 animate-pulse rounded-full bg-black" />{t("hub.next.in", { time: left })}</> : t("hub.next.live")}
          </span>
        </div>
        <div className="flex items-end gap-4">
          <div className="grid min-w-14 place-items-center rounded-2xl bg-white/90 px-3 py-1.5 leading-none text-black">
            <span className="text-[10px] font-semibold uppercase tracking-wider text-black/60">{d.dow}</span>
            <span className="font-serif text-2xl">{d.day}</span>
            <span className="text-[10px] font-semibold uppercase tracking-wider text-black/60">{d.mon}</span>
          </div>
          <div className="min-w-0 flex-1">
            <h2 className="line-clamp-2 font-serif text-2xl leading-tight">{b.party_title}</h2>
            <p className="truncate text-sm opacity-85">{formatDateTime(b.start_at)}{b.area_label ? ` · ${b.area_label}` : ""} · {t("hub.next.seats", { n: b.quantity })}</p>
          </div>
        </div>
        <Link to={`/tickets/${b.id}`} className="press flex h-14 items-center justify-center gap-2 rounded-2xl bg-accent text-base font-semibold text-on-accent shadow-soft">
          {paid ? <QrCode aria-hidden className="size-5" /> : <Sparkles aria-hidden className="size-5" />}
          {paid ? t("hub.next.show") : t("hub.next.pay")}
        </Link>
      </div>
    </section>
  );
}

/** Credit balance, the invite code and the share sheet (a copy button where there is none). */
export function ReferralCard() {
  const t = useT();
  const referrals = useFlag("referrals");
  const q = useQuery({ queryKey: ["wallet"], queryFn: () => api<WalletOut>("/me/wallet") });
  const [copied, setCopied] = useState(false);
  const w = q.data;
  if (q.isPending) return <div className="h-44 animate-shimmer rounded-3xl bg-[length:200%_100%] bg-gradient-to-r from-border/70 via-border/25 to-border/70" aria-hidden />;
  if (!w) return null;
  const link = `${window.location.origin}/register?ref=${w.referral_code}`;
  const text = t("hub.wallet.message", { amount: formatPrice(w.reward_paise) });
  const share = async () => {
    try {
      if (navigator.share) await navigator.share({ title: "Project Party", text, url: link });
      else await navigator.clipboard.writeText(`${text} ${link}`);
      if (!navigator.share) {
        setCopied(true);
        setTimeout(() => setCopied(false), 2500);
      }
    } catch {
      /* closed the share sheet, or the clipboard is blocked: the code is on screen to copy by hand */
    }
  };
  return (
    <section className={`${card} space-y-4`} aria-label={t("hub.wallet.credit")}>
      <div className="flex items-center gap-3">
        <span aria-hidden className="grid size-12 place-items-center rounded-2xl bg-coral text-black"><Gift className="size-6" /></span>
        <div className="leading-tight">
          <p className="text-sm text-muted">{t("hub.wallet.credit")}</p>
          <p className="font-serif text-3xl"><CountUp value={w.balance_paise} format={(p) => (p === 0 ? "₹0" : formatPrice(p))} /></p>
        </div>
      </div>
      {w.reward_paise > 0 && referrals && (
        <div className="space-y-3 rounded-2xl bg-background p-4">
          <p className="font-serif text-xl leading-tight">{t("hub.wallet.invite", { amount: formatPrice(w.reward_paise) })}</p>
          <p className="text-sm text-muted">{t("hub.wallet.inviteText")}</p>
          <div className="flex items-center gap-2">
            <div className="min-w-0 flex-1 rounded-xl border border-dashed border-border-strong/60 px-3 py-2">
              <p className="text-[10px] uppercase tracking-widest text-muted">{t("hub.wallet.code")}</p>
              <code className="block truncate text-base font-semibold">{w.referral_code}</code>
            </div>
            <button type="button" onClick={() => void share()} className="press h-12 shrink-0 rounded-2xl bg-lime px-5 text-sm font-bold text-black shadow-soft">{copied ? t("hub.wallet.copied") : t("hub.wallet.share")}</button>
          </div>
          {w.invited > 0 && <p className="text-xs text-muted">{t("hub.wallet.stats", { invited: w.invited, rewarded: w.rewarded })}</p>}
        </div>
      )}
    </section>
  );
}

export function AlertsCard() {
  const t = useT();
  const n = useQuery({ queryKey: ["notifications", "unread"], queryFn: () => api<NotificationPage>("/me/notifications?limit=1"), retry: false }).data?.unread ?? 0;
  const m = useQuery({ queryKey: ["messages", "unread"], queryFn: () => api<{ count: number }>("/messages/unread"), retry: false }).data?.count ?? 0;
  const row = "press flex min-h-14 items-center gap-3 px-4";
  return (
    <section aria-label={t("hub.alerts")} className="divide-y divide-border/60 overflow-hidden rounded-3xl bg-surface shadow-soft ring-1 ring-border/60">
      <Link to="/notifications" className={row}>
        <span aria-hidden className="relative grid size-10 place-items-center rounded-xl bg-border/60"><Bell className="size-5" />{n > 0 && <span className="absolute -right-0.5 -top-0.5 size-3 animate-ping-soft rounded-full bg-danger" />}{n > 0 && <span className="absolute -right-0.5 -top-0.5 size-3 rounded-full bg-danger ring-2 ring-surface" />}</span>
        <span className="flex-1 font-medium">{n > 0 ? t("hub.alertsNew", { n }) : t("hub.alertsNone")}</span>
        <ChevronRight aria-hidden className="size-5 text-muted" />
      </Link>
      <Link to="/messages" className={row}>
        <span aria-hidden className="grid size-10 place-items-center rounded-xl bg-border/60"><MessageCircle className="size-5" /></span>
        <span className="flex-1 font-medium">{m > 0 ? t("hub.messages", { n: m }) : t("nav.messages")}</span>
        <ChevronRight aria-hidden className="size-5 text-muted" />
      </Link>
    </section>
  );
}
