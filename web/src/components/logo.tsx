export function Logo({ className = "h-7" }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 24 30"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.6"
      strokeLinecap="round"
      aria-hidden
      className={`w-auto shrink-0 ${className}`}
    >
      <path d="M3 12a9 9 0 0 1 18 0v6a9 9 0 0 1-3 7M7.5 27A9 9 0 0 1 3 19v-1M7.5 13a4.5 4.5 0 0 1 9 0v5a4.5 4.5 0 0 1-9 0M12 13v6" />
    </svg>
  );
}
