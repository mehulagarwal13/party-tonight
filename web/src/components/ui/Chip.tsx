// A quiet pill for tags (vibes, rules): tinted, never loud; colour is left to the photos.
export function Chip({ children }: { children: React.ReactNode }) {
  return <span className="inline-flex items-center rounded-full bg-border/60 px-3 py-1 text-[13px] font-medium capitalize text-text/80">{children}</span>;
}
