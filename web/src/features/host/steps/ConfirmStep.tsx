import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../../../app/auth";
import { Button } from "../../../components/ui/Button";
import { api, ApiError } from "../../../lib/api";
import type { SubmitOut } from "../../../lib/types";
import { PartyCard } from "../../feed/components/PartyCard";
import { FIELD_STEP } from "../options";
import { previewItem } from "../preview";
import type { StepProps } from "./types";
import type { PartyOut } from "../../../lib/types";

const DECLARATIONS = [
  "I have permission to use this venue.",
  "I will follow local laws and noise rules.",
  "I accept the host agreement.",
];

export function ConfirmStep({ party, onSaved, goTo }: StepProps & { party: PartyOut }) {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [ticks, setTicks] = useState(DECLARATIONS.map(() => false));
  const [problems, setProblems] = useState<Record<string, string>>({});

  const submit = useMutation({
    mutationFn: () =>
      api<SubmitOut>(`/host/parties/${party.id}/submit`, { method: "POST", body: JSON.stringify({ declarations: ticks.every(Boolean) }) }),
    onSuccess: (out) => {
      onSaved(out.party);
      navigate(`/host/p/${party.id}`, { replace: true, state: { warnings: out.warnings, submitted: true } });
    },
    onError: (e) => setProblems(e instanceof ApiError && e.fields ? e.fields : { form: e instanceof ApiError ? e.message : "Something went wrong. Try again." }),
  });

  if (party.status === "live") {
    return (
      <div className="space-y-4">
        <p className="rounded-xl border border-border p-4">This party is live. Your changes are saved automatically.{party.locked_fields.length > 0 && " Some details are locked because guests have already booked."}</p>
        <Link to={`/host/p/${party.id}`}><Button full>Back to party</Button></Link>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <section className="space-y-2">
        <h2 className="text-xl">This is how guests will see it</h2>
        {user && <div className="pointer-events-none" aria-hidden><PartyCard party={previewItem(party, user)} /></div>}
      </section>

      <fieldset className="space-y-3">
        <legend className="text-xl">Before you submit</legend>
        {DECLARATIONS.map((text, i) => (
          <label key={text} className="flex min-h-11 items-start gap-3">
            <input type="checkbox" className="mt-1 h-5 w-5" checked={ticks[i]} onChange={(e) => setTicks(ticks.map((t, j) => (j === i ? e.target.checked : t)))} />
            <span>{text}</span>
          </label>
        ))}
      </fieldset>

      {Object.keys(problems).length > 0 && (
        <div role="alert" className="space-y-2 rounded-xl border border-danger p-4 text-sm">
          <p className="font-medium text-danger">Fix these before submitting:</p>
          <ul className="space-y-1">
            {Object.entries(problems).map(([field, message]) => {
              const meta = FIELD_STEP[field];
              return (
                <li key={field}>
                  {meta ? <button type="button" className="underline" onClick={() => goTo(meta.step)}>{meta.label}</button> : null}
                  {meta ? ": " : ""}{message}
                </li>
              );
            })}
          </ul>
        </div>
      )}

      <div className="flex gap-3">
        <Button type="button" variant="outline" onClick={() => goTo(5)}>Back</Button>
        <Button full loading={submit.isPending} onClick={() => { setProblems({}); submit.mutate(); }}>Submit for review</Button>
      </div>
      <p className="text-center text-sm text-muted">First-time hosts are reviewed by our team before going live. Hosts with a good record go live straight away.</p>
    </div>
  );
}
