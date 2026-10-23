/** The KapexAI mark: a trade shield with arrows going out to every market. Same as app/icon.svg. */
export function Logo({ size = 36 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" aria-hidden="true" className="logo">
      <defs>
        <linearGradient id="logo-gradient" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#b8baff" />
          <stop offset="1" stopColor="#5555ee" />
        </linearGradient>
      </defs>
      <rect width="64" height="64" rx="16" fill="url(#logo-gradient)" />
      <path
        d="M32 12l16 6v12c0 10-7 17-16 21-9-4-16-11-16-21V18z"
        fill="none"
        stroke="#0c0c16"
        strokeWidth="4"
        strokeLinejoin="round"
      />
      <path
        d="M29.5 28.5L22 21m0 0h7m-7 0v7M34.5 28.5L42 21m0 0h-7m7 0v7M29.5 33.5L22 41m0 0h7m-7 0v-7M34.5 33.5L42 41m0 0h-7m7 0v-7"
        stroke="#0c0c16"
        strokeWidth="3.6"
        strokeLinecap="round"
        fill="none"
      />
    </svg>
  );
}
