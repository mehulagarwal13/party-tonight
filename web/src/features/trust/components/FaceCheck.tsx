import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Camera, MoveLeft, MoveRight, ScanFace } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Button } from "../../../components/ui/Button";
import { api, ApiError } from "../../../lib/api";

type Start = { challenge_id: string; steps: string[]; expires_in_seconds: number };
type Result = { status: "verified" | "pending"; message: string };

const PROMPT: Record<string, string> = {
  straight: "Look straight at the camera",
  left: "Now slowly turn your head to your left",
  right: "Now slowly turn your head to your right",
};

/** The live face check: three photos taken with the camera (looking straight, then a turn each way).
 *  Nothing can be uploaded from the gallery, so it has to be a real person in front of the camera. */
export function FaceCheck() {
  const qc = useQueryClient();
  const video = useRef<HTMLVideoElement>(null);
  const stream = useRef<MediaStream | null>(null);
  const [consent, setConsent] = useState(false);
  const [challenge, setChallenge] = useState<Start | null>(null);
  const [shots, setShots] = useState<Blob[]>([]);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [outcome, setOutcome] = useState<Result | null>(null);

  const stop = useCallback(() => {
    stream.current?.getTracks().forEach((t) => t.stop());
    stream.current = null;
    setReady(false);
  }, []);
  useEffect(() => stop, [stop]);

  const finish = useMutation({
    mutationFn: (frames: Blob[]) => {
      const body = new FormData();
      body.append("challenge_id", challenge!.challenge_id);
      body.append("consent", "true");
      frames.forEach((f, i) => body.append("frames", f, `photo${i + 1}.jpg`));
      return api<Result>("/verification/face/submit", { method: "POST", body });
    },
    onSuccess: (r) => {
      stop();
      setOutcome(r);
      void qc.invalidateQueries({ queryKey: ["verification"] });
      void qc.invalidateQueries({ queryKey: ["me"] });
    },
    onError: (e) => {
      stop();
      setChallenge(null);
      setShots([]);
      setError(e instanceof ApiError ? e.message : "Something went wrong. Please try again.");
    },
  });

  const begin = useMutation({
    mutationFn: async () => {
      const c = await api<Start>("/verification/face/start", { method: "POST" });
      try {
        const media = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "user", width: { ideal: 720 }, height: { ideal: 960 } }, audio: false });
        stream.current = media;
      } catch {
        throw new ApiError(0, "camera", "We could not open your camera. Allow camera access for this site in your browser, or open this page on your phone.");
      }
      return c;
    },
    onSuccess: (c) => { setError(null); setShots([]); setChallenge(c); },
    onError: (e) => setError(e instanceof ApiError ? e.message : "Something went wrong. Please try again."),
  });

  // Attach the camera to the preview once both exist.
  useEffect(() => {
    const v = video.current;
    if (challenge && v && stream.current && v.srcObject !== stream.current) {
      v.srcObject = stream.current;
      void v.play().then(() => setReady(true)).catch(() => setReady(false));
    }
  }, [challenge]);

  const take = () => {
    const v = video.current;
    if (!v || !challenge || v.videoWidth === 0) return;
    const canvas = document.createElement("canvas");
    canvas.width = v.videoWidth;
    canvas.height = v.videoHeight;
    canvas.getContext("2d")!.drawImage(v, 0, 0); // the raw picture; only the preview is mirrored
    canvas.toBlob((blob) => {
      if (!blob) return;
      const next = [...shots, blob];
      setShots(next);
      if (next.length === challenge.steps.length) finish.mutate(next);
    }, "image/jpeg", 0.85);
  };

  if (outcome) {
    return (
      <p role="status" className="rounded-xl bg-background p-3 text-sm">
        {outcome.status === "verified" ? "✓ " : ""}{outcome.message}
      </p>
    );
  }

  if (!challenge) {
    return (
      <div className="space-y-3">
        <p className="text-sm text-muted">Like a dating app's photo check: take 3 quick photos with your camera, looking straight and then turning your head each way. We compare them with your profile picture. We never ask for an ID number.</p>
        <label className="flex min-h-11 items-start gap-3 text-sm">
          <input type="checkbox" className="mt-1 size-5 accent-primary" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
          <span>I agree that Project Party compares these photos with my profile picture. The photos are deleted straight away; only a numeric face signature of a verified person is kept, to stop one person opening several accounts. <Link to="/privacy" className="underline">Privacy</Link></span>
        </label>
        {error && <p role="alert" className="text-sm text-danger">{error}</p>}
        <Button full loading={begin.isPending} disabled={!consent} onClick={() => begin.mutate()}><ScanFace aria-hidden className="size-5" />Start the face check</Button>
      </div>
    );
  }

  const step = challenge.steps[Math.min(shots.length, challenge.steps.length - 1)];
  const sending = finish.isPending;
  return (
    <div className="space-y-3">
      <p className="text-center text-sm text-muted" aria-live="polite">Photo {Math.min(shots.length + 1, 3)} of 3</p>
      <div className="relative mx-auto aspect-[3/4] w-full max-w-xs overflow-hidden rounded-3xl bg-black">
        <video ref={video} playsInline muted autoPlay aria-label="Your camera" className="size-full -scale-x-100 object-cover" />
        <div aria-hidden className="pointer-events-none absolute inset-6 rounded-[50%] border-4 border-white/80" />
        {step !== "straight" && <span aria-hidden className="absolute inset-x-0 top-3 flex justify-center text-white">{step === "left" ? <MoveLeft className="size-8" /> : <MoveRight className="size-8" />}</span>}
      </div>
      <p role="status" className="text-center text-lg font-medium">{sending ? "Checking your photos…" : PROMPT[step]}</p>
      <ul className="flex justify-center gap-2" aria-hidden>
        {challenge.steps.map((s, i) => <li key={s + i} className={`h-2 w-10 rounded-full ${i < shots.length ? "bg-success" : i === shots.length ? "bg-primary" : "bg-border"}`} />)}
      </ul>
      <Button full disabled={!ready || sending} onClick={take}><Camera aria-hidden className="size-5" />Take photo</Button>
      <Button variant="ghost" full disabled={sending} onClick={() => { stop(); setChallenge(null); setShots([]); }}>Cancel</Button>
    </div>
  );
}
