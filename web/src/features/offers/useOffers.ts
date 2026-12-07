import { useQuery } from "@tanstack/react-query";
import { api } from "../../lib/api";
import { useCountdown } from "../booking/components/useCountdown";
import type { Offer } from "./format";

/** The offers running now. One shared query: the strip, the card badges and the offer page all read it. */
export function useActiveOffers() {
  const q = useQuery({ queryKey: ["offers", "active"], queryFn: () => api<Offer[]>("/offers/active"), staleTime: 30_000, refetchInterval: 60_000 });
  return { offers: q.data ?? [], receivedAt: q.dataUpdatedAt, isPending: q.isPending, isError: q.isError, refetch: q.refetch };
}

/** Seconds left on an offer, counted from the server's number so a wrong phone clock cannot change it. */
export function useOfferLeft(offer: Pick<Offer, "seconds_left"> | undefined, receivedAt: number): number | null {
  return useCountdown(offer?.seconds_left, receivedAt);
}
