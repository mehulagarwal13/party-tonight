import { ArrowLeft } from "lucide-react";
import { Link } from "react-router-dom";
import { CodesPanel } from "../components/CodesPanel";

export function CodesPage() {
  return (
    <section className="mx-auto max-w-xl space-y-5 py-2">
      <Link to="/host" className="inline-flex min-h-11 items-center gap-1 text-sm text-muted hover:text-text"><ArrowLeft aria-hidden className="size-4" />Host</Link>
      <h1 className="text-3xl md:text-4xl">Discount codes</h1>
      <CodesPanel base="/host/promo-codes" who="host" />
    </section>
  );
}
