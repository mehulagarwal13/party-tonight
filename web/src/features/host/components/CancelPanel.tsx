import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "../../../components/ui/Button";
import { Textarea } from "../../../components/ui/Textarea";
import { api, ApiError } from "../../../lib/api";
import type { CancelOut, GuestList } from "../../../lib/types";

/** Cancel a party that has not started. Says plainly what it costs before the host confirms. */
export function CancelPanel({ partyId, status }: { partyId: string; status: string }) {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<CancelOut | null>(null);

  const guests = useQuery({ queryKey: ["guests", partyId, "all"], queryFn: () => api<GuestList>(`/host/parties/${partyId}/guests`), enabled: open && status === "live" });
  const affected = guests.data ? Object.values(guests.data.counts).reduce((a, b) => a + b, 0) : 0;

  const cancel = useMutation({
    mutationFn: () => api<CancelOut>(`/host/parties/${partyId}/cancel`, { method: "POST", body: JSON.stringify({ reason: reason.trim() }) }),
    onSuccess: (out) => {
      setDone(out);
      void qc.invalidateQueries({ queryKey: ["host-party", partyId] });
      void qc.invalidateQueries({ queryKey: ["host-parties"] });
      void qc.invalidateQueries({ queryKey: ["me"] });
    },
    onError: (e) => setError(e instanceof ApiError ? e.message : "Something went wrong. Try again."),
  });

  if (done) {
    return (
      <p role="status" className="rounded-xl border border-border p-4 text-sm">
        The party is cancelled.{done.guests_cancelled > 0 && ` ${done.guests_cancelled} guest${done.guests_cancelled === 1 ? " was" : "s were"} refunded in full and told.`}
        {done.strike_added && ` You now have ${done.strikes} of 3 strikes.`}
      </p>
    );
  }
  if (status === "cancelled") return null; // cancelled earlier, not just now: nothing to show
  if (!open) return <Button variant="outline" full onClick={() => setOpen(true)}>Cancel this party</Button>;

  return (
    <form
      className="space-y-3 rounded-2xl border border-danger p-4"
      onSubmit={(e) => {
        e.preventDefault();
        setError(null);
        cancel.mutate();
      }}
    >
      <p className="font-medium text-danger">Cancel this party?</p>
      <p className="text-sm">
        {status === "live" && guests.isPending && "Checking who has booked…"}
        {status === "live" && guests.isError && "We could not check who has booked. Cancelling may refund guests and add a strike. Try again in a moment."}
        {status === "live" && guests.isSuccess && affected > 0 && `${affected} guest${affected === 1 ? " has" : "s have"} booked or asked to join. Everyone is refunded in full and told. This counts as a strike; three strikes pause your hosting.`}
        {(status !== "live" || (guests.isSuccess && affected === 0)) && "Nobody has booked yet, so there is no strike."}
      </p>
      <Textarea label="Why are you cancelling? (guests will see this)" rows={3} maxLength={300} value={reason} onChange={(e) => setReason(e.target.value)} />
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      <div className="flex gap-3">
        <Button type="button" variant="outline" onClick={() => setOpen(false)}>Keep party</Button>
        <Button type="submit" full loading={cancel.isPending} disabled={reason.trim().length < 5 || (status === "live" && !guests.isSuccess)}>Yes, cancel it</Button>
      </div>
    </form>
  );
}
