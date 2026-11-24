import type { ButtonHTMLAttributes } from "react";

type Props = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "outline" | "ghost";
  loading?: boolean;
  full?: boolean;
};

const styles = {
  primary: "bg-primary text-on-primary",
  outline: "border border-border bg-surface text-text",
  ghost: "text-text",
};

export function Button({ variant = "primary", loading, full, className = "", children, disabled, ...rest }: Props) {
  return (
    <button
      {...rest}
      disabled={disabled || loading}
      className={`inline-flex h-12 items-center justify-center rounded-xl px-5 text-base font-medium transition-opacity disabled:opacity-50 ${styles[variant]} ${full ? "w-full" : ""} ${className}`}
    >
      {loading ? "Please wait…" : children}
    </button>
  );
}
