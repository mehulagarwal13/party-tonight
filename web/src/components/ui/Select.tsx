import { useId, type Ref, type SelectHTMLAttributes } from "react";

type Props = SelectHTMLAttributes<HTMLSelectElement> & {
  label: string;
  error?: string;
  options: readonly (readonly [string, string])[];
  placeholder?: string;
  ref?: Ref<HTMLSelectElement>;
};

export function Select({ label, error, options, placeholder, ref, ...rest }: Props) {
  const id = useId();
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="text-sm font-medium">{label}</label>
      <select
        id={id}
        ref={ref}
        aria-invalid={!!error}
        className={`h-12 w-full rounded-2xl border bg-surface px-4 text-base shadow-soft outline-none transition focus:border-primary focus:ring-4 focus:ring-primary/10 ${error ? "border-danger" : "border-border-strong"}`}
        {...rest}
      >
        {placeholder !== undefined && <option value="">{placeholder}</option>}
        {options.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
      </select>
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
    </div>
  );
}
