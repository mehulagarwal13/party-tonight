import { useQuery } from "@tanstack/react-query";
import { Bell, ChevronRight, Megaphone, MessageCircle, ScanLine, UserCheck, Wallet, type LucideIcon } from "lucide-react";
import { Link } from "react-router-dom";
import { api } from "../../../../lib/api";
import type { HostHome } from "../../../../lib/types";

type Row = { key: string; Icon: LucideIcon; text: string; sub?: string; to: string; urgent?: boolean };

function rows(home: HostHome, unreadMessages: number): Row[] {
  const out: Row[] = home.attention.map((a) => {
    switch (a.kind) {
      case "requests":
        return { key: `r${a.party_id}`, Icon: UserCheck, text: `${a.count} ${a.count === 1 ? "request" : "requests"} to approve`, sub: a.title, to: a.to, urgent: true };
      case "scan":
        return { key: `s${a.party_id}`, Icon: ScanLine, text: "Open the door scanner", sub: `${a.title} starts soon`, to: a.to, urgent: true };
      case "announce":
        return { key: `a${a.party_id}`, Icon: Megaphone, text: "Send your guests an update", sub: `${a.title}: parking, timing, what to bring`, to: a.to };
      default:
        return { key: "upi", Icon: Wallet, text: "Add your UPI id", sub: "We cannot pay you without it", to: a.to, urgent: true };
    }
  });
  if (unreadMessages > 0) out.splice(1, 0, { key: "msg", Icon: MessageCircle, text: `${unreadMessages} unread ${unreadMessages === 1 ? "message" : "messages"}`, sub: "Guests are waiting to hear from you", to: "/messages" });
  return out.sort((a, b) => Number(!!b.urgent) - Number(!!a.urgent));
}

/** Live "needs your attention": every row is one tap to the screen that clears it. */
export function Attention({ home }: { home: HostHome }) {
  const unread = useQuery({ queryKey: ["messages", "unread"], queryFn: () => api<{ count: number }>("/messages/unread"), retry: false }).data?.count ?? 0;
  const items = rows(home, unread);
  return (
    <section aria-label="Needs your attention" className="space-y-2.5">
      <h2 className="flex items-center gap-2 text-2xl">
        Needs your attention
        {items.length > 0 && <span className="grid min-w-6 place-items-center rounded-full bg-danger px-1.5 font-sans text-xs font-semibold text-white">{items.length}</span>}
      </h2>
      {items.length === 0 ? (
        <p className="flex items-center gap-3 rounded-2xl bg-surface p-4 text-sm text-muted shadow-soft ring-1 ring-border/60"><Bell aria-hidden className="size-5 shrink-0" />All caught up. Nothing is waiting on you.</p>
      ) : (
        <ul className="space-y-2">
          {items.map((r) => (
            <li key={r.key}>
              <Link to={r.to} className={`press flex min-h-14 items-center gap-3 rounded-2xl bg-surface p-3 shadow-soft ring-1 ${r.urgent ? "ring-danger/40" : "ring-border/60"}`}>
                <span aria-hidden className={`grid size-10 shrink-0 place-items-center rounded-xl ${r.urgent ? "bg-danger/12 text-danger" : "bg-border/60"}`}><r.Icon className="size-5" /></span>
                <span className="min-w-0 flex-1 leading-tight">
                  <span className="block text-[15px] font-medium">{r.text}</span>
                  {r.sub && <span className="block truncate text-sm text-muted">{r.sub}</span>}
                </span>
                <ChevronRight aria-hidden className="size-5 shrink-0 text-muted" />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
