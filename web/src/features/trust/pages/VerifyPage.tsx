import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useAuth } from "../../../app/auth";
import { Button } from "../../../components/ui/Button";
import { Input } from "../../../components/ui/Input";
import { Select } from "../../../components/ui/Select";
import { Skeleton } from "../../../components/ui/Skeleton";
import { api, ApiError } from "../../../lib/api";
import type { VerificationOut } from "../../../lib/types";
import { FaceCheck } from "../components/FaceCheck";

const msg = (e: unknown) => (e instanceof ApiError ? e.message : "Something went wrong. Try again.");

function Section({ title, done, children }: { title: string; done: boolean; children: React.ReactNode }) {
  return (
    <section className="space-y-3 rounded-2xl border border-border bg-surface p-4">
      <h2 className="flex items-center justify-between text-xl">{title}<span className={`text-sm ${done ? "text-success" : "text-muted"}`}>{done ? "Done ✓" : "To do"}</span></h2>
      {children}
    </section>
  );
}

const ID_TYPES = [
  ["aadhaar", "Aadhaar (12 digits)"],
  ["pan", "PAN card"],
  ["passport", "Passport"],
  ["driving_licence", "Driving licence"],
  ["voter_id", "Voter ID"],
] as const;

/** One photo slot: choose or take a picture, it is sent straight to us. */
function PhotoStep({ title, hint, done, path }: { title: string; hint: string; done: boolean; path: string }) {
  const qc = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const upload = useMutation({
    mutationFn: (file: File) => {
      const body = new FormData();
      body.append("file", file);
      return api(path, { method: "PUT", body });
    },
    onSuccess: () => { setError(null); void qc.invalidateQueries({ queryKey: ["verification"] }); },
    onError: (e) => setError(msg(e)),
  });
  return (
    <div className="space-y-1.5 rounded-xl border border-border p-3">
      <p className="flex items-center justify-between font-medium">{title}<span className={`text-sm ${done ? "text-success" : "text-muted"}`}>{done ? "Added ✓" : "Needed"}</span></p>
      <p className="text-sm text-muted">{hint}</p>
      <label className="flex min-h-11 cursor-pointer items-center justify-center rounded-xl border border-border bg-surface px-4 text-sm font-medium">
        {upload.isPending ? "Sending…" : done ? "Replace photo" : "Take or choose a photo"}
        <input type="file" accept="image/*" capture="environment" className="sr-only" disabled={upload.isPending}
          onChange={(e) => { const f = e.target.files?.[0]; if (f) upload.mutate(f); e.target.value = ""; }} />
      </label>
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
    </div>
  );
}

function IdIdentity({ v }: { v: VerificationOut }) {
  const { user } = useAuth();
  const qc = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const [idType, setIdType] = useState<string>("aadhaar");
  const [idNumber, setIdNumber] = useState("");
  const declare = useMutation({
    mutationFn: () => api("/verification/declare", { method: "POST", body: JSON.stringify({ dob: user?.dob, id_type: idType, id_number: idNumber }) }),
    onSuccess: () => { setIdNumber(""); void qc.invalidateQueries({ queryKey: ["verification"] }); },
    onError: (e) => setError(e instanceof ApiError ? (Object.values(e.fields ?? {})[0] ?? e.message) : msg(e)),
  });
  const waitingForPhotos = v.status === "pending" && !(v.id_photo && v.selfie);
  return (
    <Section title="1. Identity" done={v.status === "verified"}>
      {v.status === "verified" && <p className="text-sm text-muted">Your identity is verified.</p>}
      {v.status === "pending" && !waitingForPhotos && <p className="text-sm text-muted">Our team is checking your photos. This usually takes a few hours. You will get a message when it is done.</p>}
      {waitingForPhotos && (
        <>
          <p className="text-sm text-muted">Add two photos so our team can check it is really you. Only our review team can see them, and we delete them as soon as we decide.</p>
          <PhotoStep title="Photo of your ID" hint="The side with your name, photo and date of birth. All four corners visible, no glare." done={v.id_photo} path="/verification/id-photo" />
          <PhotoStep title="Selfie with your code" hint="Write this code on paper and hold it next to your face:" done={v.selfie} path="/verification/selfie" />
          {v.challenge && <p className="rounded-xl bg-background p-3 text-center text-3xl font-semibold tracking-[0.3em]" aria-label={`Your code is ${v.challenge.split("").join(" ")}`}>{v.challenge}</p>}
        </>
      )}
      {(v.status === "none" || v.status === "rejected") && (
        <>
          {v.status === "rejected" && <p role="alert" className="text-sm text-danger">Not approved: {v.reason}. You can try again with a clearer photo.</p>}
          <p className="text-sm text-muted">We compare your ID with your account (name and date of birth {user?.dob}). We keep only a scrambled fingerprint of the number, so nobody can read it back.</p>
          <Select label="Which ID will you use?" options={ID_TYPES} value={idType} onChange={(e) => setIdType(e.target.value)} />
          <Input label="ID number" autoCapitalize="characters" autoComplete="off" value={idNumber} onChange={(e) => setIdNumber(e.target.value)} />
          {error && <p role="alert" className="text-sm text-danger">{error}</p>}
          <Button full loading={declare.isPending} disabled={idNumber.replace(/\W/g, "").length < 6} onClick={() => { setError(null); declare.mutate(); }}>Continue</Button>
        </>
      )}
    </Section>
  );
}

/** Step 1: a link sent by email. Booking and hosting need it, so a mistyped address is caught here. */
function EmailStep({ v }: { v: VerificationOut }) {
  const { user } = useAuth();
  const [sent, setSent] = useState(false);
  const [wait, setWait] = useState(0);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (wait <= 0) return;
    const t = setTimeout(() => setWait((w) => w - 1), 1000);
    return () => clearTimeout(t);
  }, [wait]);
  const send = useMutation({
    mutationFn: () => api("/me/email/verify/request", { method: "POST" }),
    onSuccess: () => { setSent(true); setWait(30); setError(null); },
    onError: (e) => setError(msg(e)),
  });
  return (
    <Section title="1. Email" done={v.email_verified}>
      {v.email_verified ? <p className="text-sm text-muted">Your email {user?.email} is confirmed.</p> : (
        <>
          <p className="text-sm text-muted">We send a link to <strong>{user?.email}</strong>. Open it on this device to confirm it is yours. This page updates by itself.</p>
          {sent && <p role="status" className="rounded-xl bg-background p-3 text-sm">Sent. Check your inbox, and the spam folder the first time.</p>}
          {error && <p role="alert" className="text-sm text-danger">{error}</p>}
          <Button full loading={send.isPending} disabled={wait > 0} onClick={() => send.mutate()}>{wait > 0 ? `Send again in ${wait}s` : sent ? "Send the link again" : "Send me the link"}</Button>
        </>
      )}
    </Section>
  );
}

/** Step 2: add a profile photo of your face, then the live face check against it. */
function FaceIdentity({ v }: { v: VerificationOut }) {
  const qc = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const photo = useMutation({
    mutationFn: (file: File) => { const body = new FormData(); body.append("file", file); return api("/me/photo", { method: "PUT", body }); },
    onSuccess: () => { setError(null); void qc.invalidateQueries({ queryKey: ["verification"] }); void qc.invalidateQueries({ queryKey: ["me"] }); },
    onError: (e) => setError(msg(e)),
  });
  return (
    <Section title="2. Face check" done={v.status === "verified"}>
      {v.status === "verified" && <p className="text-sm text-muted">Your face is verified. Others see a verified badge on your profile.</p>}
      {v.status === "pending" && <p className="text-sm text-muted">A person is looking at your photos. This usually takes a few hours, and you will get a message.</p>}
      {(v.status === "none" || v.status === "rejected") && (
        <>
          {v.status === "rejected" && <p role="alert" className="text-sm text-danger">Not approved{v.reason ? `: ${v.reason}` : ""}. You can try again with a clearer picture of your face.</p>}
          {!v.has_profile_photo ? (
            <div className="space-y-2">
              <p className="text-sm text-muted">First, add a clear profile picture of your face, looking at the camera, with nobody else in it. The check compares your live photos with it.</p>
              <label className="flex min-h-11 cursor-pointer items-center justify-center rounded-xl border border-border bg-surface px-4 text-sm font-medium">
                {photo.isPending ? "Sending…" : "Choose a profile picture"}
                <input type="file" accept="image/*" className="sr-only" disabled={photo.isPending} onChange={(e) => { const f = e.target.files?.[0]; if (f) photo.mutate(f); e.target.value = ""; }} />
              </label>
              {error && <p role="alert" className="text-sm text-danger">{error}</p>}
            </div>
          ) : (
            <>
              {!v.face_ready && <p className="text-sm text-muted">A person will check your photos, so this can take a few hours.</p>}
              <FaceCheck />
              <label className="inline-flex min-h-11 cursor-pointer items-center text-sm underline">
                Use a different profile picture
                <input type="file" accept="image/*" className="sr-only" onChange={(e) => { const f = e.target.files?.[0]; if (f) photo.mutate(f); e.target.value = ""; }} />
              </label>
              {error && <p role="alert" className="text-sm text-danger">{error}</p>}
            </>
          )}
        </>
      )}
    </Section>
  );
}

function Phone({ v, n }: { v: VerificationOut; n: number }) {
  const qc = useQueryClient();
  const [phone, setPhone] = useState("+91");
  const [code, setCode] = useState("");
  const [sent, setSent] = useState(false);
  const [wait, setWait] = useState(0); // seconds before another code may be asked for
  useEffect(() => {
    if (wait <= 0) return;
    const t = setTimeout(() => setWait((w) => w - 1), 1000);
    return () => clearTimeout(t);
  }, [wait]);
  const [error, setError] = useState<string | null>(null);
  const request = useMutation({
    mutationFn: () => api("/auth/otp/request", { method: "POST", body: JSON.stringify({ phone: phone.replace(/\s/g, "") }) }),
    onSuccess: () => { setSent(true); setWait(30); setError(null); },
    onError: (e) => setError(msg(e)),
  });
  const verify = useMutation({
    mutationFn: () => api("/auth/otp/verify", { method: "POST", body: JSON.stringify({ phone: phone.replace(/\s/g, ""), code }) }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["verification"] }),
    onError: (e) => setError(msg(e)),
  });
  return (
    <Section title={`${n}. Phone number`} done={v.phone_verified}>
      {v.phone_verified ? <p className="text-sm text-muted">Your phone number is confirmed.</p> : (
        <>
          <Input label="Phone (with country code)" type="tel" inputMode="tel" autoComplete="tel" disabled={sent} value={phone} onChange={(e) => setPhone(e.target.value)} />
          {!sent ? (
            <Button full loading={request.isPending} onClick={() => request.mutate()}>Send me a code</Button>
          ) : (
            <>
              <Input label="6-digit code" inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} />
              <Button full loading={verify.isPending} disabled={code.length !== 6} onClick={() => verify.mutate()}>Confirm</Button>
              <Button variant="ghost" disabled={wait > 0 || request.isPending} onClick={() => request.mutate()}>{wait > 0 ? `Send a new code in ${wait}s` : "Send a new code"}</Button>
              <Button variant="ghost" onClick={() => { setSent(false); setCode(""); setWait(0); }}>Use a different number</Button>
            </>
          )}
          {error && <p role="alert" className="text-sm text-danger">{error}</p>}
        </>
      )}
    </Section>
  );
}

function Host({ n }: { n: number }) {
  const { user } = useAuth();
  const qc = useQueryClient();
  const [handle, setHandle] = useState("");
  const [agree, setAgree] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const onboard = useMutation({
    mutationFn: () => api("/host/onboard", { method: "POST", body: JSON.stringify({ payout_handle: handle.trim(), agreement: agree }) }),
    onSuccess: () => { setError(null); void qc.invalidateQueries({ queryKey: ["me"] }); },
    onError: (e) => setError(e instanceof ApiError ? (Object.values(e.fields ?? {})[0] ?? e.message) : msg(e)),
  });
  return (
    <Section title={`${n}. Hosting (optional)`} done={!!user?.is_host}>
      {user?.is_host ? <p className="text-sm text-muted">You can host parties. Payouts go to your UPI id.</p> : (
        <>
          <p className="text-sm text-muted">To list parties, tell us where to send your earnings and accept the host agreement.</p>
          <Input label="Your UPI id" placeholder="name@bank" autoCapitalize="none" value={handle} onChange={(e) => setHandle(e.target.value)} />
          <label className="flex min-h-11 items-start gap-3"><input type="checkbox" className="mt-1 h-5 w-5" checked={agree} onChange={(e) => setAgree(e.target.checked)} /><span>I accept the <Link to="/host-agreement" className="underline">host agreement</Link>.</span></label>
          {error && <p role="alert" className="text-sm text-danger">{error}</p>}
          <Button full loading={onboard.isPending} disabled={!agree || handle.trim().length < 3} onClick={() => onboard.mutate()}>Become a host</Button>
        </>
      )}
    </Section>
  );
}

export function VerifyPage() {
  const v = useQuery({
    queryKey: ["verification"],
    queryFn: () => api<VerificationOut>("/verification/status"),
    // after tapping the emailed link in another tab, or while a person reviews the photos, update by itself
    refetchInterval: (q) => (q.state.data && (!q.state.data.email_verified || q.state.data.status === "pending") ? 5000 : false),
  });
  const [params] = useSearchParams();
  const next = params.get("next");
  const dest = next && /^\/(?![/\\])/.test(next) ? next : null; // where to go back to, on this site only
  const face = v.data?.method !== "id";
  const ready = v.data?.status === "verified" && v.data.phone_verified && (!face || v.data.email_verified);
  return (
    <section className="space-y-4 py-2">
      <h1 className="text-3xl">Verify your account</h1>
      <p className="text-sm text-muted">Everyone at a party is a real person. It keeps our community safe. Other guests only ever see your first name, photo and age range.</p>
      {v.isPending && <Skeleton className="h-40" />}
      {v.isError && <p role="alert" className="text-danger">Could not load your status. <button className="underline" onClick={() => void v.refetch()}>Try again</button></p>}
      {v.data && (face ? (
        <><EmailStep v={v.data} /><FaceIdentity v={v.data} /><Phone v={v.data} n={3} /><Host n={4} /></>
      ) : (
        <><IdIdentity v={v.data} /><Phone v={v.data} n={2} /><Host n={3} /></>
      ))}
      {ready && dest && <Link to={dest}><Button full>Continue where you were</Button></Link>}
    </section>
  );
}
