import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { useAuth } from "../../../app/auth";
import { Avatar } from "../../../components/ui/Avatar";
import { api } from "../../../lib/api";
import type { BlockedPerson } from "../../../lib/types";

const names = (people: BlockedPerson[]): string => {
  const [a, b] = people.map((p) => p.first_name);
  if (people.length === 1) return `${a} is going`;
  if (people.length === 2) return `${a} and ${b} are going`;
  return `${a} and ${people.length - 1} more friends are going`;
};

/** Friends (people who follow each other) with a ticket to this party, if they share it. */
export function FriendsGoing({ partyId }: { partyId: string }) {
  const { user } = useAuth();
  const q = useQuery({ queryKey: ["friends-going", partyId], queryFn: () => api<BlockedPerson[]>(`/parties/${partyId}/friends`), enabled: !!user, retry: false });
  if (!q.data || q.data.length === 0) return null;
  return (
    <section aria-label="Friends going" className="flex items-center gap-3 rounded-2xl bg-accent/10 p-3 ring-1 ring-accent/30">
      <ul className="flex -space-x-3">
        {q.data.slice(0, 4).map((p) => (
          <li key={p.username}><Link to={`/u/${p.username}`} aria-label={p.first_name} className="block rounded-full ring-2 ring-surface"><Avatar url={p.photo_url} name={p.first_name} size={36} /></Link></li>
        ))}
      </ul>
      <p className="text-sm font-medium">{names(q.data)} 🎉</p>
    </section>
  );
}
