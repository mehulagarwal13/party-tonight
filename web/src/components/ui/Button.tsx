import { Loader2 } from "lucide-react";
import type { ButtonHTMLAttributes } from "react";
import { useT } from "../../i18n";

type Props = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "outline" | "ghost";
  loading?: boolean;
  full?: boolean;
};

const styles = {
  primary: "bg-accent font-semibold text-on-accent shadow-soft hover:brightness-95",
  outline: "border border-border-strong/60 bg-surface text-text shadow-soft hover:bg-background",
  ghost: "text-text hover:bg-border/50",
};

export function Button({ variant = "primary", loading, full, className = "", children, disabled, ...rest }: Props) {
  const t = useT();
  return (
    <button
      {...rest}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      className={`inline-flex h-12 items-center justify-center gap-2 rounded-2xl px-6 text-[15px] font-medium transition duration-150 active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-50 disabled:active:scale-100 ${styles[variant]} ${full ? "w-full" : ""} ${className}`}
    >
      {loading && <Loader2 aria-hidden className="size-4 animate-spin" />}
      {loading ? <span className="sr-only">{t("common.wait")} </span> : null}
      {children}
    </button>
  );
}
