export type NavItem = {
  to: string;
  label: string;
  order: number; // left to right
  show: "always" | "signed-in" | "signed-out" | "admin";
};
