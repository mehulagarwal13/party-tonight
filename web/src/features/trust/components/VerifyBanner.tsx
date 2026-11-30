import { ShieldCheck } from "lucide-react";
import { Link, useLocation } from "react-router-dom";
import { useAuth } from "../../../app/auth";
import { useT } from "../../../i18n";

/** Shown to signed-in people who are not verified yet: browsing is open, booking and hosting are not. */
export function VerifyBanner() {
  const { user } = useAuth();
  const { pathname } = useLocation();
  const t = useT();
  if (!user || user.verification_status === "verified" || pathname === "/verify") return null;
  const status = user.verification_status;
  const text = status === "pending" ? t("verify.bannerPending") : status === "rejected" ? t("verify.bannerRejected") : t("verify.bannerNone");
  return (
    <div role="status" className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-primary/10 px-4 py-3 text-sm">
      <p className="flex items-center gap-2"><ShieldCheck aria-hidden className="size-4 shrink-0" />{text}</p>
      {status !== "pending" && <Link to="/verify" className="inline-flex min-h-11 items-center rounded-full bg-primary px-4 font-medium text-on-primary">{t("verify.bannerCta")}</Link>}
    </div>
  );
}
