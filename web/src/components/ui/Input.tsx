import { Eye, EyeOff } from "lucide-react";
import { useId, useState, type InputHTMLAttributes, type Ref } from "react";
import { useT } from "../../i18n";

type Props = InputHTMLAttributes<HTMLInputElement> & { label: string; error?: string; ref?: Ref<HTMLInputElement> };

export function Input({ label, error, className = "", ref, type, ...rest }: Props) {
  const id = useId();
  const t = useT();
  const [shown, setShown] = useState(false);
  const secret = type === "password"; // password boxes get an eye so a typo on a phone is easy to spot
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="text-sm font-medium">
        {label}
      </label>
      <div className="relative">
        <input
          id={id}
          ref={ref}
          type={secret && shown ? "text" : type}
          aria-invalid={!!error}
          aria-describedby={error ? `${id}-err` : undefined}
          className={`h-12 w-full rounded-2xl border bg-surface px-4 text-base shadow-soft outline-none transition focus:border-primary focus:ring-4 focus:ring-primary/10 ${secret ? "pr-12" : ""} ${error ? "border-danger" : "border-border-strong"} ${className}`}
          {...rest}
        />
        {secret && (
          <button type="button" onClick={() => setShown(!shown)} aria-label={shown ? t("auth.hide") : t("auth.show")} aria-pressed={shown} className="absolute right-1 top-1/2 grid size-10 -translate-y-1/2 place-items-center rounded-full text-muted hover:text-text">
            {shown ? <EyeOff aria-hidden className="size-5" /> : <Eye aria-hidden className="size-5" />}
          </button>
        )}
      </div>
      {error && (
        <p id={`${id}-err`} role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
    </div>
  );
}
