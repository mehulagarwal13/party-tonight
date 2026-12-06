import { Compass } from "lucide-react";
import { Link } from "react-router-dom";
import { EmptyState } from "../components/ui/EmptyState";
import { useT } from "../i18n";

/** A wrong link: say so kindly and point back to the parties. */
export function NotFound() {
  const t = useT();
  return (
    <EmptyState icon={Compass} title={t("notFound.title")} text={t("notFound.text")}>
      <Link to="/" className="press inline-flex h-12 items-center rounded-2xl bg-accent px-6 font-semibold text-on-accent shadow-soft">{t("notFound.cta")}</Link>
    </EmptyState>
  );
}
