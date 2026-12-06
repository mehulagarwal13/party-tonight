import { Loader2 } from "lucide-react";
import type { ButtonHTMLAttributes } from "react";
import { useT } from "../../i18n";
import { haptic } from "../../lib/haptics";

type Props = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "outline" | "ghost" | "dark";
  size?: "md" | "sm";
  loading?: boolean;
  full?: boolean;
};

const styles = {
  primary: "bg-accent font-semibold text-on-accent shadow-soft hover:brightness-95",
  dark: "bg-primary font-semibold text-on-primary shadow-soft hover:opacity-90", // the bold black call to action
  outline: "border border-border-strong/60 bg-surface text-text shadow-soft hover:bg-background",
  ghost: "text-text hover:bg-border/50",
};
const sizes = { md: "h-12 px-6 text-[15px]", sm: "min-h-11 px-4 text-sm" }; // 44 px is the floor for a thumb

export function Button({ variant = "primary", size = "md", loading, full, className = "", children, disabled, onClick, ...rest }: Props) {
  const t = useT();
  return (
    <button
      {...rest}
      onClick={(e) => {
        if (variant !== "ghost") haptic(8);
        onClick?.(e);
      }}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      className={`press inline-flex items-center justify-center gap-2 rounded-2xl font-medium disabled:cursor-not-allowed disabled:opacity-50 disabled:active:scale-100 ${sizes[size]} ${styles[variant]} ${full ? "w-full" : ""} ${className}`}
    >
      {loading && <Loader2 aria-hidden className="size-4 animate-spin" />}
      {loading ? <span className="sr-only">{t("common.wait")} </span> : null}
      {children}
    </button>
  );
}
