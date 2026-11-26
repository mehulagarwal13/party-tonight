import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useAuth } from "../../../app/auth";
import { Button } from "../../../components/ui/Button";
import { Input } from "../../../components/ui/Input";
import { api, ApiError } from "../../../lib/api";
import type { VerificationOut } from "../../../lib/types";

const msg = (e: unknown) => (e instanceof ApiError ? e.message : "Something went wrong. Try again.");

function Section({ title, done, children }: { title: string; done: boolean; children: React.ReactNode }) {
  return (
    <section className="space-y-3 rounded-2xl border border-border bg-surface p-4">
      <h2 className="flex items-center justify-between text-xl">{title}<span className={`text-sm ${done ? "text-success" : "text-muted"}`}>{done ? "Done ✓" : "To do"}</span></h2>
      {children}
    </section>
  );
}

function Identity({ v }: { v: VerificationOut }) {
  const { user } = useAuth();
  const qc = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const declare = useMutation({
    mutationFn: () => api("/verification/declare", { method: "POST", body: JSON.stringify({ dob: user?.dob }) }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["verification"] }),
    onError: (e) => setError(msg(e)),
  });
  return (
    <Section title="1. Identity" done={v.status === "verified"}>
      {v.status === "verified" && <p className="text-sm text-muted">Your identity is verified.</p>}
      {v.status === "pending" && <p className="text-sm text-muted">Our team is checking your details. You will get a message when it is done.</p>}
      {(v.status === "none" || v.status === "rejected") && (
        <>
          {v.status === "rejected" && <p role="alert" className="text-sm text-danger">Not approved: {v.reason}. You can ask again.</p>}
          <p className="text-sm text-muted">We check the date of birth on your account ({user?.dob}). We never store ID photos.</p>
          {error && <p role="alert" className="text-sm text-danger">{error}</p>}
          <Button full loading={declare.isPending} onClick={() => { setError(null); declare.mutate(); }}>Ask us to verify me</Button>
        </>
      )}
    </Section>
  );
}

function Phone({ v }: { v: VerificationOut }) {
  const qc = useQueryClient();
  const [phone, setPhone] = useState("+91");
  const [code, setCode] = useState("");
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const request = useMutation({
    mutationFn: () => api("/auth/otp/request", { method: "POST", body: JSON.stringify({ phone: phone.replace(/\s/g, "") }) }),
    onSuccess: () => { setSent(true); setError(null); },
    onError: (e) => setError(msg(e)),
  });
  const verify = useMutation({
    mutationFn: () => api("/auth/otp/verify", { method: "POST", body: JSON.stringify({ phone: phone.replace(/\s/g, ""), code }) }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["verification"] }),
    onError: (e) => setError(msg(e)),
  });
  return (
    <Section title="2. Phone number" done={v.phone_verified}>
      {v.phone_verified ? <p className="text-sm text-muted">Your phone number is confirmed.</p> : (
        <>
          <Input label="Phone (with country code)" type="tel" inputMode="tel" autoComplete="tel" value={phone} onChange={(e) => setPhone(e.target.value)} />
          {!sent ? (
            <Button full loading={request.isPending} onClick={() => request.mutate()}>Send me a code</Button>
          ) : (
            <>
              <Input label="6-digit code" inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} />
              <Button full loading={verify.isPending} disabled={code.length !== 6} onClick={() => verify.mutate()}>Confirm</Button>
              <Button variant="ghost" onClick={() => request.mutate()}>Send a new code</Button>
            </>
          )}
          {error && <p role="alert" className="text-sm text-danger">{error}</p>}
        </>
      )}
    </Section>
  );
}

function Host() {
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
    <Section title="3. Hosting (optional)" done={!!user?.is_host}>
      {user?.is_host ? <p className="text-sm text-muted">You can host parties. Payouts go to your UPI id.</p> : (
        <>
          <p className="text-sm text-muted">To list parties, tell us where to send your earnings and accept the host agreement.</p>
          <Input label="Your UPI id" placeholder="name@bank" autoCapitalize="none" value={handle} onChange={(e) => setHandle(e.target.value)} />
          <label className="flex min-h-11 items-start gap-3"><input type="checkbox" className="mt-1 h-5 w-5" checked={agree} onChange={(e) => setAgree(e.target.checked)} /><span>I accept the host agreement.</span></label>
          {error && <p role="alert" className="text-sm text-danger">{error}</p>}
          <Button full loading={onboard.isPending} disabled={!agree || handle.trim().length < 3} onClick={() => onboard.mutate()}>Become a host</Button>
        </>
      )}
    </Section>
  );
}

export function VerifyPage() {
  const v = useQuery({ queryKey: ["verification"], queryFn: () => api<VerificationOut>("/verification/status") });
  return (
    <section className="space-y-4 py-2">
      <h1 className="text-3xl">Verify your account</h1>
      <p className="text-sm text-muted">Everyone at a party is verified. It keeps our community safe.</p>
      {v.data && <><Identity v={v.data} /><Phone v={v.data} /><Host /></>}
    </section>
  );
}
