const base = import.meta.env.VITE_API_URL ?? "";

// A round face with a soft ring; without a photo, a warm tinted initial. Photos are lazy: avatars are never the first thing on screen.
export function Avatar({ url, name, size = 80 }: { url: string | null; name: string; size?: number }) {
  const box = { width: size, height: size };
  return url ? (
    <img src={`${base}${url}`} alt="" width={size} height={size} loading="lazy" decoding="async" className="shrink-0 rounded-full bg-border object-cover ring-2 ring-surface" style={box} />
  ) : (
    <div
      aria-hidden
      className="flex shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-border to-border-strong/40 font-serif ring-2 ring-surface"
      style={{ ...box, fontSize: size * 0.42 }}
    >
      {name.slice(0, 1).toUpperCase()}
    </div>
  );
}
