import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Heart } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../../../app/auth";
import { useT } from "../../../i18n";
import { api } from "../../../lib/api";

const KEY = ["saved", "ids"];

/** The heart: save a party to come back to. Signed-out people are taken to sign in first. */
export function SaveButton({ partyId, className = "" }: { partyId: string; className?: string }) {
  const { user } = useAuth();
  const t = useT();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const ids = useQuery({ queryKey: KEY, queryFn: () => api<string[]>("/me/saved/ids"), enabled: !!user, staleTime: 60_000 });
  const saved = ids.data?.includes(partyId) ?? false;
  const toggle = useMutation({
    mutationFn: (next: boolean) => api(`/me/saved/${partyId}`, { method: next ? "PUT" : "DELETE" }),
    onMutate: async (next) => {
      await qc.cancelQueries({ queryKey: KEY });
      const before = qc.getQueryData<string[]>(KEY) ?? [];
      qc.setQueryData(KEY, next ? [...before, partyId] : before.filter((x) => x !== partyId)); // feels instant
      return { before };
    },
    onError: (_e, _n, ctx) => qc.setQueryData(KEY, ctx?.before),
    onSettled: () => void qc.invalidateQueries({ queryKey: ["saved"] }),
  });
  return (
    <button
      type="button"
      aria-pressed={saved}
      aria-label={saved ? t("party.unsave") : t("party.save")}
      onClick={(e) => {
        e.preventDefault(); // inside a card link: tapping the heart must not open the party
        e.stopPropagation();
        if (!user) return navigate(`/login?next=${encodeURIComponent(window.location.pathname)}`);
        toggle.mutate(!saved);
      }}
      className={`grid size-10 place-items-center rounded-full bg-white/90 text-black shadow-soft backdrop-blur transition active:scale-90 ${className}`}
    >
      <Heart aria-hidden className={`size-[18px] transition ${saved ? "fill-danger text-danger" : ""}`} />
    </button>
  );
}
