// Outlined pill, never filled: colour is reserved for photos.
export function Chip({ children }: { children: React.ReactNode }) {
  return <span className="inline-flex items-center rounded-full border border-border px-3 py-1 text-sm">{children}</span>;
}
