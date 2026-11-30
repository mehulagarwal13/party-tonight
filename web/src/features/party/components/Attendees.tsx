import { useQuery } from "@tanstack/react-query";
import { useAuth } from "../../../app/auth";
import { Avatar } from "../../../components/ui/Avatar";
import { VerifiedBadge } from "../../../components/ui/VerifiedBadge";
import { api } from "../../../lib/api";
import type { AttendeesOut } from "../../../lib/types";

/** Who is going: first name, photo and age range only. Shown to signed-in people. */
export function Attendees({ partyId }: { partyId: string }) {
  const { user } = useAuth();
  const q = useQuery({ queryKey: ["attendees", partyId], queryFn: () => api<AttendeesOut>(`/parties/${partyId}/attendees`), enabled: !!user, retry: false });
  if (!q.data || q.data.count === 0) return null;
  const solo = q.data.people.filter((p) => p.solo).length;
  return (
    <section className="space-y-2" aria-label="Who is going">
      <h2 className="text-xl">Who’s going <span className="text-sm text-muted">({q.data.count})</span></h2>
      <ul className="flex flex-wrap gap-3">
        {q.data.people.map((p, i) => (
          <li key={i} className="w-16 text-center">
            <Avatar url={p.photo_url} name={p.first_name} size={56} />
            <p className="flex items-center justify-center gap-0.5 text-xs"><span className="truncate">{p.first_name}</span>{p.verified && <VerifiedBadge size={12} />}</p>
            <p className="text-xs text-muted">{p.age_range}</p>
          </li>
        ))}
      </ul>
      {solo > 0 && <p className="text-sm text-muted">{solo} {solo === 1 ? "person is" : "people are"} coming solo.</p>}
    </section>
  );
}
