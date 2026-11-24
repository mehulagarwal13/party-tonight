/** True inside the Capacitor app shell. Browser-only features (camera, QR) go behind this file. */
export const isNative = (): boolean =>
  Boolean((window as unknown as { Capacitor?: { isNativePlatform?: () => boolean } }).Capacitor?.isNativePlatform?.());
