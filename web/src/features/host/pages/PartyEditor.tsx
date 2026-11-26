import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Skeleton } from "../../../components/ui/Skeleton";
import { api } from "../../../lib/api";
import type { PartyOut } from "../../../lib/types";
import { STATUS_LABEL, STEP_NAMES } from "../options";
import { BasicsStep } from "../steps/BasicsStep";
import { ConfirmStep } from "../steps/ConfirmStep";
import { PlaceStep } from "../steps/PlaceStep";
import { PricingStep } from "../steps/PricingStep";
import { RulesStep } from "../steps/RulesStep";
import { VibeStep } from "../steps/VibeStep";

export function PartyEditor() {
  const { id } = useParams();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [params, setParams] = useSearchParams();
  const step = Math.min(6, Math.max(1, Number(params.get("step")) || 1));

  const { data: party, isPending, isError } = useQuery({
    queryKey: ["host-party", id],
    queryFn: () => api<PartyOut>(`/host/parties/${id}`),
    enabled: !!id,
    retry: false,
  });

  const goTo = (n: number) => setParams({ step: String(n) }, { replace: true });

  // Every save hands back the whole listing, so one cache entry always matches the server.
  const onSaved = (p: PartyOut, next?: number) => {
    qc.setQueryData(["host-party", p.id], p);
    void qc.invalidateQueries({ queryKey: ["host-parties"] });
    if (!id) navigate(`/host/p/${p.id}/edit?step=${next ?? 2}`, { replace: true });
    else if (next) goTo(next);
  };

  if (id && isPending) return <Skeleton className="mt-6 h-64" />;
  if (id && isError) return <p className="py-16 text-center text-muted">Listing not found.</p>;

  if (party && !["draft", "rejected", "live"].includes(party.status)) {
    return (
      <section className="space-y-3 py-6">
        <h1 className="text-3xl">{party.title}</h1>
        <p className="text-muted">This listing is {STATUS_LABEL[party.status].toLowerCase()} and can no longer be edited.</p>
        <Link to={`/host/p/${party.id}`} className="underline">Back to the party</Link>
      </section>
    );
  }

  const props = { party, onSaved, goTo };
  return (
    <section className="space-y-5 py-4">
      <div className="space-y-2">
        <Link to={party ? `/host/p/${party.id}` : "/host"} className="text-sm text-muted underline">← Back</Link>
        <h1 className="text-3xl">{party?.title ?? "New party"}</h1>
        {party?.status === "rejected" && (
          <p role="alert" className="rounded-xl border border-danger p-3 text-sm text-danger">Needs changes: {party.rejection_reason}</p>
        )}
        {party?.status === "live" && party.locked_fields.length > 0 && (
          <p className="rounded-xl border border-border p-3 text-sm text-muted">Guests have booked, so the time, place, prices, age and cancellation rules are locked. You can still change the description, photos and house rules.</p>
        )}
        <p className="text-sm text-muted">Step {step} of 6 · {STEP_NAMES[step - 1]}</p>
        <div className="flex gap-1.5" aria-hidden>
          {STEP_NAMES.map((_, i) => <div key={i} className={`h-1.5 flex-1 rounded-full ${i < step ? "bg-primary" : "bg-border"}`} />)}
        </div>
      </div>

      {step === 1 && <BasicsStep {...props} />}
      {party && step === 2 && <VibeStep {...props} party={party} />}
      {party && step === 3 && <PlaceStep {...props} party={party} />}
      {party && step === 4 && <PricingStep {...props} party={party} />}
      {party && step === 5 && <RulesStep {...props} party={party} />}
      {party && step === 6 && <ConfirmStep {...props} party={party} />}
    </section>
  );
}
