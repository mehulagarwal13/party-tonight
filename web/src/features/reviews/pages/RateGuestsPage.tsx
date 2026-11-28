import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Avatar } from "../../../components/ui/Avatar";
import { Button } from "../../../components/ui/Button";
import { Skeleton } from "../../../components/ui/Skeleton";
import { api, ApiError } from "../../../lib/api";
import type { ReviewableGuest } from "../../../lib/types";
import { ReportSheet } from "../components/ReportSheet";

function GuestCard({ partyId, guest }: { partyId: string; guest: ReviewableGuest }) {
  const qc = useQueryClient();
  const [stars, setStars] = useState(0);
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const rate = useMutation({
    mutationFn: () => api("/reviews", { method: "POST", body: JSON.stringify({ party_id: partyId, subject: guest.username, stars, text }) }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["reviewable", partyId] }),
    onError: (e) => setError(e instanceof ApiError ? e.message : "Something went wrong. Try again."),
  });

  return (
    <li className="space-y-3 rounded-2xl border border-border bg-surface p-4">
      <div className="flex items-center gap-3">
        <Avatar url={guest.photo_url} name={guest.first_name} size={48} />
        <p className="font-medium">{guest.first_name}</p>
      </div>
      <div role="radiogroup" aria-label={`Rate ${guest.first_name}`} className="flex gap-1">
        {[1, 2, 3, 4, 5].map((n) => (
          <button key={n} type="button" role="radio" aria-checked={stars === n} aria-label={`${n} star${n === 1 ? "" : "s"}`} onClick={() => setStars(n)} className="h-11 w-11 rounded-lg border border-border text-lg">
            {n <= stars ? "★" : "☆"}
          </button>
        ))}
      </div>
      <input aria-label={`A note about ${guest.first_name}`} value={text} onChange={(e) => setText(e.target.value)} maxLength={500} placeholder="A note (optional)" className="h-12 w-full rounded-xl border border-border bg-background px-4 text-base outline-none focus:border-primary" />
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      <div className="flex items-center justify-between gap-3">
        <Button disabled={stars === 0} loading={rate.isPending} onClick={() => { setError(null); rate.mutate(); }}>Send rating</Button>
        <ReportSheet partyId={partyId} subject={guest.username} label="Report" />
      </div>
    </li>
  );
}

export function RateGuestsPage() {
  const { id = "" } = useParams();
  const guests = useQuery({ queryKey: ["reviewable", id], queryFn: () => api<ReviewableGuest[]>(`/host/parties/${id}/reviewable-guests`), retry: false });

  if (guests.isError && !guests.data) return <p className="py-16 text-center text-muted">Party not found.</p>;
  return (
    <section className="space-y-4 py-2">
      <div className="space-y-1">
        <Link to={`/host/p/${id}`} className="text-sm text-muted underline">← Back to party</Link>
        <h1 className="text-2xl">Rate your guests</h1>
        <p className="text-sm text-muted">Only guests who checked in are listed. Ratings open when the party ends.</p>
      </div>
      {guests.isPending && <Skeleton className="h-32" />}
      {guests.data?.length === 0 && <p className="py-10 text-center text-muted">Nobody left to rate.</p>}
      <ul className="space-y-3">{guests.data?.map((g) => <GuestCard key={g.username} partyId={id} guest={g} />)}</ul>
    </section>
  );
}
