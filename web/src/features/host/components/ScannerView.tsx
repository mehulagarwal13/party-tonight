import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Avatar } from "../../../components/ui/Avatar";
import { Button } from "../../../components/ui/Button";
import { Input } from "../../../components/ui/Input";
import { ScanError, startScanner, type ScanProblem } from "../../../lib/native";
import type { CheckInOut } from "../../../lib/types";
import { createCooldown, resultFromError, type ScanResult } from "../scan";

const TONE_TEXT = { success: "text-success", warn: "text-warning", error: "text-danger" };
const TONE_BORDER = { success: "border-success", warn: "border-warning", error: "border-danger" };
const SHOW_RESULT_MS = 4000;

type Shown = { result: ScanResult; guest?: CheckInOut };

type Props = {
  heading: string;
  subtitle?: string;
  backTo?: { to: string; label: string };
  notLive?: boolean;
  summary?: { checked_in: number; expected: number };
  /** Sends one scanned ticket to the server. */
  checkIn: (token: string) => Promise<CheckInOut>;
  afterCheckIn: () => void;
  /** Where to check guests in by name when the camera is not an option. */
  fallbackTo?: string;
};

/** The camera, the result card and the manual box. The host's page and a door link share it. */
export function ScannerView(props: Props) {
  const s = props.summary;
  const [shown, setShown] = useState<Shown | null>(null);
  const [problem, setProblem] = useState<ScanProblem | null>(null);
  const [manual, setManual] = useState("");
  const busy = useRef(false);
  const accept = useRef(createCooldown(1500));
  const hideTimer = useRef<ReturnType<typeof setTimeout>>(undefined);
  // The parent passes new functions on every render (each check-in refetches its counts). Read
  // them through a ref so the camera below starts once, not again after every guest.
  const latest = useRef(props);
  useEffect(() => {
    latest.current = props;
  });

  const show = useCallback((s: Shown) => {
    setShown(s);
    clearTimeout(hideTimer.current);
    hideTimer.current = setTimeout(() => setShown(null), SHOW_RESULT_MS);
  }, []);

  // One check-in at a time: a scan that arrives while another is in flight is dropped (the
  // camera will read the code again a moment later if it is still in view).
  const checkIn = useCallback(
    async (token: string) => {
      if (busy.current) return;
      busy.current = true;
      try {
        const guest = await latest.current.checkIn(token);
        show({ result: { tone: "success", title: "Checked in", detail: "" }, guest });
        navigator.vibrate?.(150);
        latest.current.afterCheckIn();
      } catch (e) {
        show({ result: resultFromError(e) });
        navigator.vibrate?.([100, 60, 100]);
      } finally {
        busy.current = false;
      }
    },
    [show],
  );

  useEffect(() => {
    let cancelled = false;
    let stop: (() => Promise<void>) | undefined;
    startScanner("qr-reader", (text) => accept.current(text) && void checkIn(text))
      .then((handle) => (cancelled ? void handle.stop() : (stop = handle.stop)))
      .catch((e) => !cancelled && setProblem(e instanceof ScanError ? e.problem : "unavailable"));
    return () => {
      cancelled = true;
      void stop?.();
      clearTimeout(hideTimer.current);
    };
  }, [checkIn]);

  return (
    <section className="space-y-4 py-2">
      <div className="space-y-1">
        {props.backTo && <Link to={props.backTo.to} className="text-sm text-muted underline">← {props.backTo.label}</Link>}
        <h1 className="text-2xl">{props.heading}</h1>
        {props.subtitle && <p className="text-sm text-muted">{props.subtitle}</p>}
      </div>

      {props.notLive && <p role="alert" className="rounded-xl border border-warning p-3 text-sm text-warning">This party is not live, so nobody can check in yet.</p>}

      {s && (
        <div className="space-y-1.5">
          <p className="text-lg font-medium">{s.checked_in} of {s.expected} guests checked in</p>
          <div className="h-1.5 overflow-hidden rounded-full bg-border" role="presentation">
            <div className="h-full rounded-full bg-accent transition-all" style={{ width: `${s.expected ? (s.checked_in / s.expected) * 100 : 0}%` }} />
          </div>
        </div>
      )}

      {problem ? (
        <div role="alert" className="space-y-2 rounded-2xl border border-border p-4">
          <p className="font-medium">{problem === "denied" ? "Camera access is off" : "No camera found"}</p>
          <p className="text-sm text-muted">
            {problem === "denied"
              ? "Allow camera access for this site in your browser settings, then reload. You can still check guests in by name from the guest list."
              : "Check guests in by name from the guest list."}
          </p>
        </div>
      ) : (
        <div id="qr-reader" className="min-h-64 overflow-hidden rounded-2xl border border-border bg-surface" />
      )}

      <div role="status" aria-live="polite" className="min-h-24">
        {shown && (
          <div className={`flex items-center gap-3 rounded-2xl border-2 bg-surface p-4 ${TONE_BORDER[shown.result.tone]}`}>
            {shown.guest && <Avatar url={shown.guest.guest_photo_url} name={shown.guest.guest_first_name} size={56} />}
            <div className="min-w-0">
              <p className={`text-lg font-medium ${TONE_TEXT[shown.result.tone]}`}>
                {shown.guest ? `${shown.guest.guest_first_name} is in` : shown.result.title}
              </p>
              <p className="text-sm text-muted">
                {shown.guest ? `${shown.guest.quantity} guest${shown.guest.quantity === 1 ? "" : "s"} · ${shown.guest.tier_name}${shown.guest.companions?.length ? ` · with ${shown.guest.companions.join(", ")}` : ""}` : shown.result.detail}
              </p>
            </div>
          </div>
        )}
      </div>

      {props.fallbackTo && <Link to={props.fallbackTo} className="block rounded-2xl border border-border p-4 text-sm font-medium underline">Can’t scan? Check guests in by name</Link>}
      <details className="rounded-2xl border border-border p-4">
        <summary className="cursor-pointer text-sm font-medium">Have a ticket code? Enter it</summary>
        <form
          className="mt-3 space-y-3"
          onSubmit={(e) => {
            e.preventDefault();
            if (manual.trim()) void checkIn(manual.trim());
          }}
        >
          <Input label="Ticket code" value={manual} onChange={(e) => setManual(e.target.value)} autoCapitalize="none" autoCorrect="off" spellCheck={false} />
          <Button type="submit" variant="outline" full>Check in</Button>
        </form>
      </details>
    </section>
  );
}
