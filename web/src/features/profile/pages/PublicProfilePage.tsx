import { useQuery } from "@tanstack/react-query";
import { useParams } from "react-router-dom";
import { Avatar } from "../../../components/ui/Avatar";
import { Chip } from "../../../components/ui/Chip";
import { Skeleton } from "../../../components/ui/Skeleton";
import { api } from "../../../lib/api";
import type { PublicProfile } from "../../../lib/types";

export function PublicProfilePage() {
  const { username = "" } = useParams();
  const { data, isPending, isError } = useQuery({
    queryKey: ["u", username],
    queryFn: () => api<PublicProfile>(`/u/${encodeURIComponent(username)}`),
    retry: false,
  });

  if (isPending) return <Skeleton className="mt-6 h-40" />;
  if (isError) return <p className="py-10 text-center text-muted">Profile not found.</p>;

  return (
    <section className="space-y-4 py-6">
      <div className="flex items-center gap-4">
        <Avatar url={data.photo_url} name={data.first_name} size={96} />
        <div>
          <h1 className="text-3xl">{data.first_name}</h1>
          <p className="text-sm text-muted">
            @{data.username} · {data.age_range}
            {data.city ? ` · ${data.city}` : ""}
          </p>
          {data.rating_count > 0 && <p className="text-sm">★ {data.rating_avg.toFixed(1)} ({data.rating_count})</p>}
        </div>
      </div>
      {data.bio && <p>{data.bio}</p>}
      {data.interests.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {data.interests.map((i) => <Chip key={i}>{i}</Chip>)}
        </div>
      )}
    </section>
  );
}
