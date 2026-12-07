import { WifiOff } from "lucide-react";
import { useEffect, useState } from "react";
import { useT } from "../i18n";

/** A slim bar when the phone loses its connection; it says "back online" for a moment after. Falls back to nothing without the events. */
export function OfflineBanner() {
  const t = useT();
  const [state, setState] = useState<"online" | "offline" | "back">(() => (typeof navigator !== "undefined" && navigator.onLine === false ? "offline" : "online"));
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    const off = () => {
      clearTimeout(timer);
      setState("offline");
    };
    const on = () => {
      clearTimeout(timer);
      setState("back");
      timer = setTimeout(() => setState("online"), 2500);
    };
    window.addEventListener("offline", off);
    window.addEventListener("online", on);
    return () => {
      window.removeEventListener("offline", off);
      window.removeEventListener("online", on);
      clearTimeout(timer);
    };
  }, []);
  if (state === "online") return null;
  return (
    <div role="status" className={`fixed inset-x-0 top-0 z-50 flex items-center justify-center gap-2 px-4 pb-1.5 pt-[max(0.375rem,env(safe-area-inset-top))] text-center text-xs font-semibold ${state === "offline" ? "bg-primary text-on-primary" : "bg-lime text-black"}`}>
      {state === "offline" && <WifiOff aria-hidden className="size-3.5 shrink-0" />}
      {state === "offline" ? t("net.offline") : t("net.online")}
    </div>
  );
}
