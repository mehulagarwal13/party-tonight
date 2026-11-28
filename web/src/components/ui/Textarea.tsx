import { useId, type Ref, type TextareaHTMLAttributes } from "react";

type Props = TextareaHTMLAttributes<HTMLTextAreaElement> & { label: string; error?: string; hint?: string; ref?: Ref<HTMLTextAreaElement> };

export function Textarea({ label, error, hint, ref, ...rest }: Props) {
  const id = useId();
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="text-sm font-medium">{label}</label>
      <textarea
        id={id}
        ref={ref}
        rows={4}
        aria-invalid={!!error}
        className={`w-full rounded-2xl border bg-surface p-4 text-base shadow-soft outline-none transition focus:border-primary focus:ring-4 focus:ring-primary/10 ${error ? "border-danger" : "border-border-strong"}`}
        {...rest}
      />
      {hint && !error && <p className="text-sm text-muted">{hint}</p>}
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
    </div>
  );
}
