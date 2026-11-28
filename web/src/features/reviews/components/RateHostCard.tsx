import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "../../../components/ui/Button";
import { Card } from "../../../components/ui/Card";
import { api, ApiError } from "../../../lib/api";

/** After a party, the guest rates the host. This is what builds a host's reputation. */
export function RateHostCard({ bookingId, partyId, hostName, hostUsername }: { bookingId: string; partyId: string; hostName: string; hostUsername: string }) {
  const qc = useQueryClient();
  const [stars, setStars] = useState(0);
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const rate = useMutation({
    mutationFn: () => api("/reviews", { method: "POST", body: JSON.stringify({ party_id: partyId, subject: hostUsername, stars, text: text.trim() }) }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["booking", bookingId] }),
    onError: (e) => setError(e instanceof ApiError ? e.message : "Something went wrong. Try again."),
  });
  return (
    <Card className="space-y-3">
      <p className="font-serif text-xl">How was {hostName}'s party?</p>
      <p className="text-sm text-muted">Your rating helps the next guest decide. The host sees it too.</p>
      <div role="radiogroup" aria-label={`Rate ${hostName}`} className="flex gap-1">
        {[1, 2, 3, 4, 5].map((n) => (
          <button key={n} type="button" role="radio" aria-checked={stars === n} aria-label={`${n} star${n === 1 ? "" : "s"}`} onClick={() => setStars(n)} className="h-11 w-11 rounded-lg border border-border text-lg">
            {n <= stars ? "★" : "☆"}
          </button>
        ))}
      </div>
      <input aria-label="A note about the party" value={text} onChange={(e) => setText(e.target.value)} maxLength={500} placeholder="A note (optional)" className="h-12 w-full rounded-xl border border-border bg-background px-4 text-base outline-none focus:border-primary" />
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      <Button full disabled={stars === 0} loading={rate.isPending} onClick={() => { setError(null); rate.mutate(); }}>Send rating</Button>
    </Card>
  );
}
