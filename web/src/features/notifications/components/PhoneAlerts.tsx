import { BellRing } from "lucide-react";
import { ApiError } from "../../../lib/api";
import { Button } from "../../../components/ui/Button";
import { usePush } from "../usePush";

/** Switch phone alerts on or off for this device. Hidden when the site has them turned off. */
export function PhoneAlerts() {
  const { state, enable, disable } = usePush();
  if (state === "unavailable") return null;
  const failure = enable.error ?? disable.error;
  return (
    <section className="space-y-2 rounded-3xl bg-surface p-4 shadow-soft ring-1 ring-border/60" aria-label="Phone alerts">
      <div className="flex items-start gap-3">
        <span aria-hidden className="grid size-10 shrink-0 place-items-center rounded-xl bg-border/60"><BellRing className="size-5" /></span>
        <div className="min-w-0 flex-1 leading-tight">
          <p className="font-medium">Alerts on this device</p>
          <p className="text-sm text-muted">
            {state === "on" && "On. You will hear about approvals, seats that open up, messages and reminders, even when the app is closed."}
            {state === "off" && "Get a buzz when a host approves you (you have 2 hours to pay) or a seat opens up."}
            {state === "blocked" && "Blocked in your browser settings. Allow notifications for this site to turn them on."}
            {state === "unsupported" && "This browser cannot show alerts. On an iPhone, add the app to your home screen first."}
          </p>
        </div>
        {state === "off" && <Button className="h-10 px-4 text-sm" loading={enable.isPending} onClick={() => enable.mutate()}>Turn on</Button>}
        {state === "on" && <Button variant="outline" className="h-10 px-4 text-sm" loading={disable.isPending} onClick={() => disable.mutate()}>Turn off</Button>}
      </div>
      {failure && <p role="alert" className="text-sm text-danger">{failure instanceof ApiError ? failure.message : failure instanceof Error ? failure.message : "Something went wrong."}</p>}
    </section>
  );
}
