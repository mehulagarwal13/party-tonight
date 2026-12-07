import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../../../app/auth";
import { Button } from "../../../components/ui/Button";
import { api, ApiError } from "../../../lib/api";
import type { PartyPublic, WaitlistOut } from "../../../lib/types";

/** For a sold-out party: get in line, see your place, leave the line. */
export function Waitlist({ party }: { party: PartyPublic }) {
  const { user } = useAuth();
  const qc = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const place = useQuery({
    queryKey: ["waitlist", party.id],
    queryFn: () => api<WaitlistOut>(`/parties/${party.id}/waitlist`),
    enabled: !!user,
    retry: false,
  });
  const refresh = () => void qc.invalidateQueries({ queryKey: ["waitlist", party.id] });
  const join = useMutation({
    mutationFn: () => {
      const tier = party.tiers.find((t) => t.on_sale && t.seats_left === 0) ?? party.tiers[0];
      return api<WaitlistOut>(`/parties/${party.id}/waitlist`, { method: "POST", body: JSON.stringify({ tier_id: tier.id, quantity: 1 }) });
    },
    onSuccess: () => { setError(null); refresh(); },
    onError: (e) => setError(e instanceof ApiError ? e.message : "Something went wrong. Try again."),
  });
  const leave = useMutation({
    mutationFn: () => api(`/parties/${party.id}/waitlist`, { method: "DELETE" }),
    // reset, not refetch: the refetch is a 404 and a failed refetch would keep the old place shown
    onSuccess: () => { setError(null); void qc.resetQueries({ queryKey: ["waitlist", party.id] }); },
    onError: (e) => setError(e instanceof ApiError ? e.message : "Something went wrong. Try again."),
  });

  if (!user) return <Link to={`/login?next=${encodeURIComponent(`/p/${party.slug}`)}`}><Button className="min-w-44">Sign in to join the waitlist</Button></Link>;
  if (place.data) {
    return (
      <div className="text-right">
        <p className="text-sm font-medium">You are number {place.data.position} in line</p>
        <button type="button" disabled={leave.isPending} onClick={() => leave.mutate()} className="text-sm text-muted underline disabled:opacity-50">Leave the waitlist</button>
        {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      </div>
    );
  }
  return (
    <div className="text-right">
      <Button className="min-w-44" loading={join.isPending} onClick={() => join.mutate()}>Join the waitlist</Button>
      {error && <p role="alert" className="mt-1 text-sm text-danger">{error}</p>}
    </div>
  );
}
