import { CloudOff } from "lucide-react";
import { useT } from "../../i18n";
import { Button } from "./Button";

/** A friendly card for a list that failed to load: what happened, and a button to try again. */
export function LoadError({ message, onRetry }: { message: string; onRetry: () => void }) {
  const t = useT();
  return (
    <div role="alert" className="mx-auto max-w-sm space-y-4 py-14 text-center">
      <div aria-hidden className="mx-auto grid size-20 place-items-center rounded-full bg-surface shadow-soft ring-1 ring-border/60"><CloudOff className="size-9 text-muted" /></div>
      <p className="text-sm text-muted">{message}</p>
      <Button variant="outline" onClick={onRetry}>{t("home.retry")}</Button>
    </div>
  );
}
