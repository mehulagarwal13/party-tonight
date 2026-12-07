import { useQuery } from "@tanstack/react-query";
import { MapPin } from "lucide-react";
import { useParams } from "react-router-dom";
import { useAuth } from "../../../app/auth";
import { Avatar } from "../../../components/ui/Avatar";
import { Chip } from "../../../components/ui/Chip";
import { Skeleton } from "../../../components/ui/Skeleton";
import { SuperhostBadge } from "../../../components/ui/SuperhostBadge";
import { VerifiedBadge } from "../../../components/ui/VerifiedBadge";
import { api } from "../../../lib/api";
import type { PublicProfile } from "../../../lib/types";
import { ReviewList } from "../../reviews/components/ReviewList";
import { BlockButton } from "../components/BlockButton";
import { FollowButton } from "../components/FollowButton";
import { Stars } from "../../reviews/components/Stars";
import { LevelBadge } from "../../points/components/LevelBadge";
import { ReportSheet } from "../../reviews/components/ReportSheet";

export function PublicProfilePage() {
  const { username = "" } = useParams();
  const { user } = useAuth();
  const { data, isPending, isError } = useQuery({
    queryKey: ["u", username],
    queryFn: () => api<PublicProfile>(`/u/${encodeURIComponent(username)}`),
    retry: false,
  });

  if (isPending) return <Skeleton className="mt-6 h-40" />;
  if (isError) return <p className="py-10 text-center text-muted">Profile not found.</p>;

  return (
    <section className="mx-auto max-w-xl space-y-6 py-4">
      <div className="flex items-center gap-5 rounded-[32px] bg-surface p-5 shadow-soft ring-1 ring-border/60">
        <Avatar url={data.photo_url} name={data.first_name} size={96} />
        <div className="min-w-0 space-y-1">
          <h1 className="flex items-center gap-2 text-4xl leading-tight">{data.first_name}{data.verified && <VerifiedBadge size={26} />}{data.superhost && <SuperhostBadge />}</h1>
          <p className="flex flex-wrap items-center gap-x-2 text-sm text-muted">
            <span>@{data.username}</span><span>· {data.age_range}</span>
            {data.city && <span className="inline-flex items-center gap-1">· <MapPin aria-hidden className="size-3.5" />{data.city}</span>}
          </p>
          {data.level && <LevelBadge level={data.level} />}
          {data.rating_count > 0 ? (
            <p className="flex items-center gap-2 text-sm font-medium"><Stars value={data.rating_avg} /> {data.rating_avg.toFixed(1)} <span className="font-normal text-muted">({data.rating_count} review{data.rating_count === 1 ? "" : "s"})</span></p>
          ) : <p className="text-sm text-muted">{data.is_host ? "New host" : "No reviews yet"}</p>}
        </div>
      </div>
      {data.is_host && <p className="text-sm text-muted">{data.followers === 1 ? "1 follower" : `${data.followers} followers`}</p>}
      {user && user.username !== data.username && <FollowButton username={data.username} name={data.first_name} />}
      {data.bio && <p className="text-[17px] leading-relaxed">{data.bio}</p>}
      {data.interests.length > 0 && <div className="flex flex-wrap gap-2">{data.interests.map((i) => <Chip key={i}>{i}</Chip>)}</div>}
      {data.badges.length > 0 && (
        <ul aria-label="Badges" className="flex flex-wrap gap-2">
          {data.badges.map((b) => <li key={b} className="rounded-full bg-accent/10 px-3 py-1 text-sm font-medium ring-1 ring-accent/40">🏅 {b}</li>)}
        </ul>
      )}
      <section className="space-y-3" aria-label="Reviews">
        <h2 className="text-2xl">Reviews</h2>
        <ReviewList username={data.username} />
      </section>
      {user && user.username !== data.username && (
        <div className="flex flex-wrap items-center gap-2">
          <ReportSheet subject={data.username} label={`Report ${data.first_name}`} />
          <BlockButton username={data.username} name={data.first_name} />
        </div>
      )}
    </section>
  );
}
