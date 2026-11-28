import QRCode from "qrcode";
import { useEffect, useRef } from "react";

/** The ticket QR: black on white at a large size, so it scans from a dim phone screen. */
export function QrCode({ text, size = 280 }: { text: string; size?: number }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    if (ref.current) void QRCode.toCanvas(ref.current, text, { width: size, margin: 2, color: { dark: "#000000", light: "#ffffff" } }).catch(() => undefined);
  }, [text, size]);
  return <canvas ref={ref} role="img" aria-label="Your ticket QR code" width={size} height={size} className="mx-auto h-auto max-w-full rounded-xl border border-border" />;
}
