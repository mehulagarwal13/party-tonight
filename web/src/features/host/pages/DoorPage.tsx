import { useQuery } from "@tanstack/react-query";
import { DoorClosed } from "lucide-react";
import { useParams } from "react-router-dom";
import { Skeleton } from "../../../components/ui/Skeleton";
import { api, ApiError } from "../../../lib/api";
import type { CheckInOut, DoorInfo } from "../../../lib/types";
import { ScannerView } from "../components/ScannerView";

/** What a friend sees when the host sends a door link: the scanner for one party, no sign-in. */
export function DoorPage() {
  const { token = "" } = useParams();
  const headers = { "X-Door-Pass": token };
  const info = useQuery({
    queryKey: ["door", token],
    queryFn: () => api<DoorInfo>("/door/me", { headers }),
    refetchInterval: 10_000,
    retry: false,
  });
  if (info.isPending) return <Skeleton className="mt-6 h-64" />;
  if (info.isError && !info.data) {
    const gone = info.error instanceof ApiError && info.error.status === 401;
    return (
      <section className="mx-auto max-w-md space-y-3 py-16 text-center">
        <DoorClosed aria-hidden className="mx-auto size-12 text-muted" />
        <h1 className="text-3xl">{gone ? "This door link has stopped working" : "Could not open the door link"}</h1>
        <p className="text-muted">{gone ? "Ask the host for a new link." : "Check your connection and try again."}</p>
      </section>
    );
  }
  const d = info.data!;
  return (
    <ScannerView
      heading={d.party_title}
      subtitle={`Door: ${d.label}`}
      summary={{ checked_in: d.checked_in, expected: d.expected }}
      checkIn={(t) => api<CheckInOut>("/door/checkin", { method: "POST", body: JSON.stringify({ token: t }), headers })}
      afterCheckIn={() => void info.refetch()}
    />
  );
}
