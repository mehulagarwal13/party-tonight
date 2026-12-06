import { useQuery } from "@tanstack/react-query";
import { Bell, Heart, Home, LogIn, MessageCircle, PartyPopper, ShieldCheck, Ticket, User, UserPlus, type LucideIcon } from "lucide-react";
import { Suspense } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { Skeleton } from "../components/ui/Skeleton";
import { api } from "../lib/api";
import type { NotificationPage } from "../lib/types";
import { en } from "../i18n/en";
import { LanguageSwitch, useT } from "../i18n";
import { ThemeSwitch } from "../components/ThemeSwitch";
import { OfflineBanner } from "../components/OfflineBanner";
import { PullToRefresh } from "../components/PullToRefresh";
import { VerifyBanner } from "../features/trust/components/VerifyBanner";
import { ConsentHost } from "../features/consent/ConsentHost";
import { useAuth } from "./auth";
import type { NavItem } from "./nav";

// Every src/features/<name>/nav.ts exporting `navItems` adds tabs, so nobody edits this file.
const modules = import.meta.glob<{ navItems: NavItem[] }>("../features/*/nav.ts", { eager: true });
const ALL_ITEMS = Object.values(modules).flatMap((m) => m.navItems).sort((a, b) => a.order - b.order);

const ICONS: Record<string, LucideIcon> = {
  "/": Home,
  "/tickets": Ticket,
  "/host": PartyPopper,
  "/notifications": Bell,
  "/me": User,
  "/login": LogIn,
  "/register": UserPlus,
  "/admin": ShieldCheck,
};

function Tab({ to, label, end, badge, bar }: { to: string; label: string; end?: boolean; badge?: number; bar: "top" | "bottom" }) {
  const Icon = ICONS[to];
  const pill = (
    <>
      {Icon && <Icon aria-hidden className={bar === "bottom" ? "size-[22px]" : "size-4"} strokeWidth={2} />}
      {badge ? (
        <span aria-label={`${badge} unread`} className={`min-w-5 rounded-full bg-danger px-1.5 text-center text-[11px] font-semibold text-white ${bar === "bottom" ? "absolute -right-1 -top-1 min-w-4 !px-1 !text-[10px] ring-2 ring-surface" : ""}`}>
          {badge > 9 ? "9+" : badge}
        </span>
      ) : null}
    </>
  );
  return (
    <NavLink
      to={to}
      end={end}
      className={({ isActive }) =>
        bar === "bottom"
          ? `press relative flex min-h-14 flex-1 flex-col items-center justify-center gap-0.5 text-[11px] font-medium ${isActive ? "font-semibold text-text" : "text-muted"}`
          : `relative flex h-10 items-center gap-2 rounded-full px-4 text-sm font-medium transition-colors ${isActive ? "bg-accent text-on-accent" : "text-muted hover:bg-border/60 hover:text-text"}`
      }
    >
      {({ isActive }) =>
        bar === "bottom" ? (
          <>
            <span className={`relative grid h-8 w-14 place-items-center rounded-full transition-colors duration-200 ${isActive ? "bg-accent text-on-accent shadow-soft" : ""}`}>{pill}</span>
            <span>{label}</span>
          </>
        ) : (
          <>
            {pill}
            <span>{label}</span>
          </>
        )
      }
    </NavLink>
  );
}

function Wordmark() {
  return (
    <Link to="/" className="flex items-center gap-2 whitespace-nowrap font-serif text-xl tracking-tight">
      <span aria-hidden className="grid size-8 shrink-0 place-items-center rounded-xl bg-primary text-on-primary shadow-soft">
        <PartyPopper className="size-[18px]" />
      </span>
      Project Party
    </Link>
  );
}

// One nav, two layouts: a thumb-reachable glass bar at the bottom on phones, a top bar on desktop.
export function Layout() {
  const { user } = useAuth();
  const t = useT();
  const { pathname } = useLocation();
  const wide = pathname === "/" || pathname === "/admin"; // the feed and the admin console use the full width
  const mid = /^\/p\/[^/]+$/.test(pathname); // a party page has a side column for booking
  const visible = (show: NavItem["show"]) =>
    show === "always" || (show === "admin" ? user?.role === "admin" : (show === "signed-in") === !!user);
  // A cheap poll so a time-limited alert (an approval gives 2 hours to pay) is seen on any screen.
  const unread = useQuery({
    queryKey: ["notifications", "unread"],
    queryFn: () => api<NotificationPage>("/me/notifications?limit=1"),
    enabled: !!user,
    refetchInterval: 30_000,
    retry: false,
  }).data?.unread;
  const unreadMessages = useQuery({
    queryKey: ["messages", "unread"],
    queryFn: () => api<{ count: number }>("/messages/unread"),
    enabled: !!user,
    refetchInterval: 30_000,
    retry: false,
  }).data?.count;
  const inbox = user && (
    <Link to="/messages" aria-label={unreadMessages ? `${t("nav.messages")}, ${unreadMessages}` : t("nav.messages")} className="press relative grid size-11 place-items-center rounded-full text-muted hover:bg-border/60 hover:text-text">
      <MessageCircle aria-hidden className="size-5" />
      {unreadMessages ? <span aria-hidden className="absolute -right-0.5 -top-0.5 min-w-4 rounded-full bg-danger px-1 text-center text-[10px] font-semibold text-white">{unreadMessages > 9 ? "9+" : unreadMessages}</span> : null}
    </Link>
  );
  const savedLink = user && (
    <Link to="/saved" aria-label={t("nav.saved")} className="press grid size-11 place-items-center rounded-full text-muted hover:bg-border/60 hover:text-text">
      <Heart aria-hidden className="size-5" />
    </Link>
  );
  const navLabel = (to: string, fallback: string) => (`nav.${to}` in en ? t(`nav.${to}` as keyof typeof en) : fallback);
  const items = ALL_ITEMS.filter((i) => visible(i.show));
  const tabs = (bar: "top" | "bottom") =>
    items.map((i) => <Tab key={i.to} to={i.to} label={navLabel(i.to, i.label)} end={i.to === "/"} bar={bar} badge={i.to === "/notifications" ? unread : undefined} />);
  return (
    <div className="min-h-dvh">
      <header className="sticky top-0 z-30 hidden border-b border-border/60 bg-background/80 backdrop-blur-xl md:block">
        <nav className="mx-auto flex max-w-6xl items-center justify-between px-6 py-3">
          <Wordmark />
          <div className="flex items-center gap-1">{tabs("top")}{savedLink}<Link to="/about" className="ml-1 rounded-full px-3 py-2 text-sm font-medium text-muted transition hover:bg-border/60 hover:text-text">{t("nav.about")}</Link><LanguageSwitch className="ml-2" /><ThemeSwitch className="ml-2" />{inbox}</div>
        </nav>
      </header>
      <header className="flex items-center justify-between px-4 pt-[max(0.75rem,env(safe-area-inset-top))] md:hidden">
        <Wordmark />
        <div className="flex items-center gap-0.5"><LanguageSwitch compact /><ThemeSwitch compact />{savedLink}{inbox}</div>
      </header>
      <OfflineBanner />
      <PullToRefresh />
      <main className={`mx-auto w-full px-4 pt-4 pb-32 md:px-6 md:pb-14 ${wide ? "max-w-6xl" : mid ? "max-w-5xl" : "max-w-3xl"}`}>
        <VerifyBanner />
        <div key={pathname} className="animate-page">
          <Suspense fallback={<Skeleton className="mt-6 h-64" />}>
            <Outlet />
          </Suspense>
        </div>
        <footer className="mt-14 flex flex-wrap gap-x-5 gap-y-1 border-t border-border/70 pt-4 text-xs text-muted">
          <Link to="/about" className="inline-block min-h-11 py-3 hover:text-text">{t("nav.about")}</Link>
          <Link to="/help" className="inline-block min-h-11 py-3 hover:text-text">{t("footer.help")}</Link>
          <a href="/terms" className="inline-block min-h-11 py-3 hover:text-text">{t("footer.terms")}</a>
          <a href="/privacy" className="inline-block min-h-11 py-3 hover:text-text">{t("footer.privacy")}</a>
          <a href="/community" className="inline-block min-h-11 py-3 hover:text-text">{t("footer.community")}</a>
          <a href="/refunds" className="inline-block min-h-11 py-3 hover:text-text">{t("footer.refunds")}</a>
          <a href="/grievance" className="inline-block min-h-11 py-3 hover:text-text">{t("footer.grievance")}</a>
          <a href="/host-agreement" className="inline-block min-h-11 py-3 hover:text-text">{t("footer.host")}</a>
        </footer>
      </main>
      <nav aria-label="Main" className={`fixed inset-x-3 bottom-[max(0.75rem,env(safe-area-inset-bottom))] z-30 rounded-[28px] border border-border/70 bg-surface/80 px-1 shadow-lift backdrop-blur-2xl backdrop-saturate-150 md:hidden ${mid ? "hidden" : "flex"}`}>
        {tabs("bottom")}
      </nav>
      <ConsentHost />
    </div>
  );
}
