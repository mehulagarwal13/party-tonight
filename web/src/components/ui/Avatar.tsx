export function Avatar({ url, name, size = 80 }: { url: string | null; name: string; size?: number }) {
  const base = import.meta.env.VITE_API_URL ?? "";
  return url ? (
    <img src={`${base}${url}`} alt="" width={size} height={size} className="rounded-full border border-border object-cover" style={{ width: size, height: size }} />
  ) : (
    <div
      aria-hidden
      className="flex items-center justify-center rounded-full border border-border bg-surface font-serif text-2xl"
      style={{ width: size, height: size }}
    >
      {name.slice(0, 1).toUpperCase()}
    </div>
  );
}
