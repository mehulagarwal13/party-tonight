import { Download } from "lucide-react";
import { useState } from "react";
import { Button } from "../../../components/ui/Button";
import { ApiError } from "../../../lib/api";
import { downloadFile } from "../../../lib/download";

/** Everything we hold about me, as a file to keep. */
export function YourData() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const go = async () => {
    setBusy(true);
    setError(null);
    try { await downloadFile("/me/export", "project-party-my-data.json"); } catch (e) { setError(e instanceof ApiError ? e.message : "Could not download."); }
    setBusy(false);
  };
  return (
    <div className="space-y-2 rounded-2xl border border-border bg-surface p-4">
      <p className="font-medium">Your data</p>
      <p className="text-sm text-muted">Download a file with everything Project Party holds about you: your profile, bookings, payments, messages you sent and more. Identity photos are never kept, so they are not in it.</p>
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      <Button variant="outline" loading={busy} onClick={() => void go()}><Download aria-hidden className="size-4" />Download my data</Button>
    </div>
  );
}
