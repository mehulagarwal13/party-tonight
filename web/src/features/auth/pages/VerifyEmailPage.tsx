import { useMutation } from "@tanstack/react-query";
import { CheckCircle2, XCircle } from "lucide-react";
import { useEffect, useRef } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Button } from "../../../components/ui/Button";
import { Skeleton } from "../../../components/ui/Skeleton";
import { api, ApiError } from "../../../lib/api";

/** The page the confirmation email links to. */
export function VerifyEmailPage() {
  const [params] = useSearchParams();
  const token = params.get("token") ?? "";
  const started = useRef(false);
  const confirm = useMutation({ mutationFn: () => api("/auth/email/verify", { method: "POST", body: JSON.stringify({ token }) }) });
  useEffect(() => {
    if (token && !started.current) {
      started.current = true; // a link works once: never send it twice (StrictMode runs effects twice)
      confirm.mutate();
    }
  }, [token, confirm]);
  return (
    <section className="mx-auto max-w-md space-y-5 py-14 text-center">
      {!token && <><XCircle aria-hidden className="mx-auto size-14 text-danger" /><h1 className="text-3xl">This link is not complete</h1></>}
      {token && (confirm.isIdle || confirm.isPending) && <Skeleton className="mx-auto h-24 w-24 !rounded-full" />}
      {confirm.isSuccess && <><CheckCircle2 aria-hidden className="mx-auto size-14 text-success" /><h1 className="text-3xl">Email confirmed</h1><p className="text-muted">You will now get booking, reminder and payout emails.</p></>}
      {confirm.isError && <><XCircle aria-hidden className="mx-auto size-14 text-danger" /><h1 className="text-3xl">Link not valid</h1><p role="alert" className="text-muted">{confirm.error instanceof ApiError ? confirm.error.message : "Something went wrong."} You can ask for a new one in your profile.</p></>}
      <Link to="/me"><Button variant="outline">Go to my profile</Button></Link>
    </section>
  );
}
