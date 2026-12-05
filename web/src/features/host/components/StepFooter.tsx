import { useEffect, useRef } from "react";
import { Button } from "../../../components/ui/Button";
import type { Problem } from "../required";
import { saveLabel, type SaveState } from "../useAutosave";

type Props = { onBack?: () => void; loading?: boolean; saveState?: SaveState; nextLabel?: string; problems?: Problem[] };

/** Back and Continue, the autosave status, and what is still missing if Continue was refused. */
export function StepFooter({ onBack, loading, saveState = "idle", nextLabel = "Save and continue", problems = [] }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const shown = problems.length > 0;
  useEffect(() => {
    if (shown) box.current?.scrollIntoView({ block: "center", behavior: "smooth" }); // so it cannot be missed
  }, [shown]);
  return (
    <div className="space-y-2">
      {shown && (
        <div ref={box} role="alert" className="space-y-1.5 rounded-2xl border border-danger bg-danger/5 p-4 text-sm">
          <p className="font-medium text-danger">You cannot continue yet. Please fill in:</p>
          <ul className="space-y-1">
            {problems.map((p) => <li key={p.field}><strong>{p.label}</strong>: {p.message}</li>)}
          </ul>
        </div>
      )}
      <div className="flex gap-3">
        {onBack && <Button type="button" variant="outline" onClick={onBack}>Back</Button>}
        <Button type="submit" full loading={loading}>{nextLabel}</Button>
      </div>
      <p role="status" className="min-h-5 text-center text-sm text-muted">{saveLabel(saveState)}</p>
    </div>
  );
}
