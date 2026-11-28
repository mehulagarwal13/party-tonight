import type { NavItem } from "../../app/nav";

export const navItems: NavItem[] = [
  { to: "/login", label: "Sign in", order: 90, show: "signed-out" },
  { to: "/register", label: "Join", order: 91, show: "signed-out" },
];
