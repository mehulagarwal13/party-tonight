import { Button } from "../../../components/ui/Button";
import { saveLabel, type SaveState } from "../useAutosave";

type Props = { onBack?: () => void; loading?: boolean; saveState?: SaveState; nextLabel?: string };

/** Back and Continue, plus the autosave status. */
export function StepFooter({ onBack, loading, saveState = "idle", nextLabel = "Save and continue" }: Props) {
  return (
    <div className="space-y-2">
      <div className="flex gap-3">
        {onBack && <Button type="button" variant="outline" onClick={onBack}>Back</Button>}
        <Button type="submit" full loading={loading}>{nextLabel}</Button>
      </div>
      <p role="status" className="min-h-5 text-center text-sm text-muted">{saveLabel(saveState)}</p>
    </div>
  );
}
