/**
 * The KapexAI mark: a dashed orbit (the road around the world) round a marigold dot (you).
 * Same as app/icon.svg. It does not move: the page keeps its motion for things that mean something.
 */
export function Logo({ size = 36 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" aria-hidden="true" className="logo">
      <circle cx="32" cy="32" r="31" fill="#16292d" />
      <circle cx="32" cy="32" r="20" fill="none" stroke="#7fd8be" strokeWidth="3.6" strokeDasharray="7.5 6" />
      <circle cx="32" cy="32" r="8.5" fill="#f2b866" />
    </svg>
  );
}
