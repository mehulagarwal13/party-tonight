import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

/** A friendly nothing-here-yet: a round icon, a headline, one line, and the one thing to do next. */
export function EmptyState({ icon: Icon, title, text, children }: { icon: LucideIcon; title: string; text?: string; children?: ReactNode }) {
  return (
    <div className="mx-auto max-w-sm space-y-3 py-10 text-center">
      <div aria-hidden className="mx-auto grid size-20 place-items-center rounded-full bg-surface shadow-soft ring-1 ring-border/60"><Icon className="size-9 text-muted" /></div>
      <p className="font-serif text-2xl">{title}</p>
      {text && <p className="text-sm text-muted">{text}</p>}
      {children && <div className="pt-1">{children}</div>}
    </div>
  );
}
