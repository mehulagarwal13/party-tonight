import { NavLink, Outlet } from "react-router-dom";
import { useAuth } from "./auth";
import type { NavItem } from "./nav";

// Every src/features/<name>/nav.ts exporting `navItems` adds tabs, so nobody edits this file.
const modules = import.meta.glob<{ navItems: NavItem[] }>("../features/*/nav.ts", { eager: true });
const ALL_ITEMS = Object.values(modules).flatMap((m) => m.navItems).sort((a, b) => a.order - b.order);

function Tab({ to, label, end }: { to: string; label: string; end?: boolean }) {
  return (
    <NavLink
      to={to}
      end={end}
      className={({ isActive }) =>
        `flex min-h-12 flex-1 items-center justify-center text-sm md:flex-none md:px-4 ${isActive ? "font-semibold" : "text-muted"}`
      }
    >
      {label}
    </NavLink>
  );
}

// One nav, two layouts: a thumb-reachable bar at the bottom on phones, a top bar on desktop.
export function Layout() {
  const { user } = useAuth();
  const visible = (show: NavItem["show"]) =>
    show === "always" || (show === "admin" ? user?.role === "admin" : (show === "signed-in") === !!user);
  const tabs = ALL_ITEMS.filter((i) => visible(i.show)).map((i) => (
    <Tab key={i.to} to={i.to} label={i.label} end={i.to === "/"} />
  ));
  return (
    <div className="min-h-dvh">
      <header className="hidden border-b border-border md:block">
        <nav className="mx-auto flex max-w-3xl items-center justify-between px-4 py-2">
          <span className="font-serif text-xl">Project Party</span>
          <div className="flex">{tabs}</div>
        </nav>
      </header>
      <main className="mx-auto w-full max-w-3xl px-4 pt-[max(1rem,env(safe-area-inset-top))] pb-28 md:pb-10">
        <Outlet />
        <footer className="mt-10 flex flex-wrap gap-x-4 gap-y-1 border-t border-border pt-4 text-xs text-muted">
          <a href="/terms" className="underline">Terms</a><a href="/privacy" className="underline">Privacy</a>
          <a href="/community" className="underline">Community guidelines</a><a href="/refunds" className="underline">Refund policy</a>
        </footer>
      </main>
      <nav className="fixed inset-x-0 bottom-0 flex border-t border-border bg-surface pb-[env(safe-area-inset-bottom)] md:hidden">{tabs}</nav>
    </div>
  );
}
