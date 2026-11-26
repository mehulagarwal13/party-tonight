/** True inside the Capacitor app shell. Browser-only features (camera, QR) go behind this file. */
export const isNative = (): boolean =>
  Boolean((window as unknown as { Capacitor?: { isNativePlatform?: () => boolean } }).Capacitor?.isNativePlatform?.());

export type ScanProblem = "denied" | "unavailable";

/** Turns whatever the camera layer threw into one of two things the UI can explain. */
export function classifyScanError(e: unknown): ScanProblem {
  const text = `${(e as { name?: string })?.name ?? ""} ${(e as { message?: string })?.message ?? e}`.toLowerCase();
  return /notallowed|permission|denied|dismissed/.test(text) ? "denied" : "unavailable";
}

export class ScanError extends Error {
  constructor(public problem: ScanProblem) {
    super(problem);
  }
}

export type ScanHandle = { stop: () => Promise<void> };

/**
 * Start the rear camera inside the element and call `onCode` for every QR code it reads.
 * This is the ONLY place that knows which scanning library is used: a Capacitor barcode plugin
 * can replace this function later without touching any screen. The library is loaded on demand,
 * so it is not part of the main bundle.
 */
export async function startScanner(elementId: string, onCode: (text: string) => void): Promise<ScanHandle> {
  try {
    const { Html5Qrcode } = await import("html5-qrcode");
    const scanner = new Html5Qrcode(elementId, { verbose: false });
    await scanner.start({ facingMode: "environment" }, { fps: 10, qrbox: { width: 240, height: 240 } }, onCode, () => {});
    return {
      stop: async () => {
        try {
          await scanner.stop();
        } catch {
          /* already stopped */
        }
        scanner.clear();
      },
    };
  } catch (e) {
    throw new ScanError(classifyScanError(e));
  }
}
