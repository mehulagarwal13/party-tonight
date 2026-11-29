import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api } from "../../lib/api";

type PushConfig = { enabled: boolean; public_key: string | null };
export type PushState = "unavailable" | "unsupported" | "blocked" | "off" | "on";

/** The browser wants the public key as bytes, not as text. */
export function keyToBytes(key: string): Uint8Array<ArrayBuffer> {
  const padded = (key + "=".repeat((4 - (key.length % 4)) % 4)).replace(/-/g, "+").replace(/_/g, "/");
  const raw = atob(padded);
  const out = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
  return out;
}

const supported = () => typeof window !== "undefined" && "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;

/** Phone alerts: whether this device gets them, and the switch to change it. */
export function usePush() {
  const qc = useQueryClient();
  const config = useQuery({ queryKey: ["push", "config"], queryFn: () => api<PushConfig>("/push/config"), staleTime: 3_600_000, retry: false });
  const [on, setOn] = useState(false);
  const [permission, setPermission] = useState<NotificationPermission>(typeof Notification === "undefined" ? "default" : Notification.permission);

  useEffect(() => {
    let alive = true;
    void (async () => {
      if (!supported()) return;
      const reg = await navigator.serviceWorker.getRegistration();
      const subscribed = !!(await reg?.pushManager.getSubscription());
      if (alive) {
        setOn(subscribed);
        setPermission(Notification.permission);
      }
    })();
    return () => { alive = false; };
  }, []);

  const enable = useMutation({
    mutationFn: async () => {
      const key = config.data?.public_key;
      if (!key) throw new Error("Alerts are not switched on yet.");
      const result = await Notification.requestPermission();
      setPermission(result);
      if (result !== "granted") throw new Error("Alerts are blocked for this site in your browser settings.");
      const reg = await navigator.serviceWorker.ready;
      const sub = (await reg.pushManager.getSubscription()) ?? (await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyToBytes(key) }));
      await api("/me/push", { method: "POST", body: JSON.stringify(sub.toJSON()) });
    },
    onSuccess: () => { setOn(true); void qc.invalidateQueries({ queryKey: ["push"] }); },
  });
  const disable = useMutation({
    mutationFn: async () => {
      const reg = await navigator.serviceWorker.getRegistration();
      const sub = await reg?.pushManager.getSubscription();
      if (sub) {
        await api("/me/push/unsubscribe", { method: "POST", body: JSON.stringify({ endpoint: sub.endpoint }) });
        await sub.unsubscribe();
      }
    },
    onSuccess: () => setOn(false),
  });

  const state: PushState = !config.data?.enabled ? "unavailable" : !supported() ? "unsupported" : permission === "denied" ? "blocked" : on ? "on" : "off";
  return { state, enable, disable };
}
