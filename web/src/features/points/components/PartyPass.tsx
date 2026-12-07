import { useQuery } from "@tanstack/react-query";
import { Download, Share2 } from "lucide-react";
import { useEffect, useState } from "react";
import { useAuth } from "../../../app/auth";
import { Button } from "../../../components/ui/Button";
import { Skeleton } from "../../../components/ui/Skeleton";
import { api } from "../../../lib/api";
import { renderPassImage } from "../passImage";
import { POINTS_KEY, type MyPoints } from "../types";

/** My shareable Party Pass: a picture of my tier card, streak and a QR to my public profile.
 *  Shared as an image where the phone allows it, otherwise saved to the device. */
export function PartyPass({ className = "" }: { className?: string }) {
  const { user } = useAuth();
  const { data } = useQuery({ queryKey: POINTS_KEY, queryFn: () => api<MyPoints>("/me/points"), enabled: !!user, staleTime: 30_000 });
  const [image, setImage] = useState<{ blob: Blob; url: string } | null>(null);
  const [failed, setFailed] = useState(false);
  const name = user?.full_name.split(" ")[0] ?? "";
  const username = user?.username;
  const verified = user?.verification_status === "verified";
  const tier = data?.level;
  const streakWeeks = data?.streak.weeks;
  const points = data?.balance;
  useEffect(() => {
    if (!username || !tier || streakWeeks === undefined || points === undefined) return;
    let url: string | null = null;
    let live = true;
    renderPassImage({ name, username, verified, tier, streakWeeks, points, url: `${window.location.origin}/u/${username}` })
      .then((blob) => {
        if (!live) return;
        url = URL.createObjectURL(blob);
        setImage({ blob, url });
      })
      .catch(() => live && setFailed(true));
    return () => {
      live = false;
      setImage(null); // never show an image whose address was just revoked
      if (url) URL.revokeObjectURL(url);
    };
  }, [name, username, verified, tier, streakWeeks, points]);
  if (!user) return null;
  if (failed) return <p className="text-sm text-muted">could not make your pass. try again in a moment.</p>;
  if (!image) return <Skeleton className={`aspect-[4/5] w-full ${className}`} />;
  const file = () => new File([image.blob], "my-party-pass.png", { type: "image/png" });
  const save = () => {
    const a = document.createElement("a");
    a.href = image.url;
    a.download = "my-party-pass.png";
    a.click();
  };
  const share = async () => {
    try {
      if (navigator.canShare?.({ files: [file()] })) await navigator.share({ files: [file()], title: "my party pass", text: `i am a ${tier?.name} on project party` });
      else save();
    } catch {
      /* closed the share sheet */
    }
  };
  return (
    <div className={`space-y-3 ${className}`}>
      <img src={image.url} alt={`My party pass: ${tier?.name}${streakWeeks ? `, ${streakWeeks} weeks in a row` : ""}`} className="mx-auto w-full max-w-xs rounded-3xl shadow-lift" />
      <div className="flex gap-2">
        <Button full onClick={() => void share()}><Share2 aria-hidden className="mr-2 size-4" />share my pass</Button>
        <Button variant="outline" aria-label="Save the image" onClick={save}><Download aria-hidden className="size-5" /></Button>
      </div>
    </div>
  );
}
