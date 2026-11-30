import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "react-router-dom";
import { api } from "../../../lib/api";
import type { CheckInOut, CheckInSummary, PartyOut } from "../../../lib/types";
import { ScannerView } from "../components/ScannerView";

/** The host's own scanner. A friend at the door uses a door link instead (see DoorPage). */
export function ScanPage() {
  const { id = "" } = useParams();
  const qc = useQueryClient();
  const party = useQuery({ queryKey: ["host-party", id], queryFn: () => api<PartyOut>(`/host/parties/${id}`), retry: false });
  const summary = useQuery({
    queryKey: ["checkin-summary", id],
    queryFn: () => api<CheckInSummary>(`/host/parties/${id}/checkin-summary`),
    refetchInterval: 10_000,
    retry: false,
  });
  if (party.isError && !party.data && summary.isError) return <p className="py-16 text-center text-muted">Party not found.</p>;
  return (
    <ScannerView
      heading="Check in guests"
      subtitle={party.data?.title}
      backTo={party.data ? { to: "/host", label: "Your parties" } : { to: "/helping", label: "Parties you help with" }}
      notLive={!!party.data && party.data.status !== "live"}
      summary={summary.data}
      checkIn={(token) => api<CheckInOut>("/host/checkin", { method: "POST", body: JSON.stringify({ token }) })}
      afterCheckIn={() => void qc.invalidateQueries({ queryKey: ["checkin-summary", id] })}
      fallbackTo={`/host/p/${id}/guests`}
    />
  );
}
