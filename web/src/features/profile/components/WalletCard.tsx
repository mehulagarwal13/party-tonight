import { useQuery } from "@tanstack/react-query";
import { Gift } from "lucide-react";
import { useState } from "react";
import { Button } from "../../../components/ui/Button";
import { api } from "../../../lib/api";
import { useFlag } from "../../../lib/flags";
import { formatPrice } from "../../../lib/money";
import type { WalletOut } from "../../../lib/types";

/** Credit balance and the invite link. A friend who comes to a paid party earns both people credit. */
export function WalletCard() {
  const q = useQuery({ queryKey: ["wallet"], queryFn: () => api<WalletOut>("/me/wallet") });
  const [copied, setCopied] = useState(false);
  const referrals = useFlag("referrals");
  const w = q.data;
  if (!w) return null;
  const link = `${window.location.origin}/register?ref=${w.referral_code}`;
  const share = async () => {
    const text = `Join me on Project Party. Sign up with my link and we both get ${formatPrice(w.reward_paise)} credit after you go to your first paid party.`;
    try {
      if (navigator.share) await navigator.share({ title: "Project Party", text, url: link });
      else { await navigator.clipboard.writeText(`${text} ${link}`); setCopied(true); setTimeout(() => setCopied(false), 2500); }
    } catch { /* closed the share sheet */ }
  };
  return (
    <div className="space-y-3 rounded-3xl bg-surface p-5 shadow-soft ring-1 ring-border/60">
      <div className="flex items-center gap-3">
        <span aria-hidden className="grid size-10 place-items-center rounded-full bg-primary text-on-primary"><Gift className="size-5" /></span>
        <div className="leading-tight">
          <p className="text-sm text-muted">Your credit</p>
          <p className="font-serif text-2xl">{formatPrice(w.balance_paise)}</p>
        </div>
      </div>
      {w.reward_paise > 0 && referrals && (
        <>
          <p className="text-sm text-muted">Invite a friend. When they go to their first paid party, you each get {formatPrice(w.reward_paise)}. Credit pays up to half of a ticket. {w.invited > 0 && `${w.invited} invited, ${w.rewarded} rewarded.`}</p>
          <div className="flex items-center gap-2">
            <code className="flex-1 truncate rounded-xl bg-background px-3 py-2 text-sm">{w.referral_code}</code>
            <Button variant="outline" onClick={() => void share()}>{copied ? "Copied" : "Share invite"}</Button>
          </div>
        </>
      )}
    </div>
  );
}
