import { NavLink, Outlet } from "react-router-dom";
import { useAuth } from "./auth";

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
  const tabs = (
    <>
      <Tab to="/" label="Home" end />
      {user && <Tab to="/host" label="Host" />}
      {user ? <Tab to="/me" label="Profile" /> : <Tab to="/login" label="Sign in" />}
    </>
  );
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
      </main>
      <nav className="fixed inset-x-0 bottom-0 flex border-t border-border bg-surface pb-[env(safe-area-inset-bottom)] md:hidden">{tabs}</nav>
    </div>
  );
}
