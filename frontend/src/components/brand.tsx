import { cn } from "@/lib/cn";

/** An S-shaped route between two stops. */
export function Mark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={cn("size-8", className)} aria-hidden>
      <rect width="32" height="32" rx="7" fill="#2370cd" />
      <path d="M22 9h-8.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H10" fill="none" stroke="#fff" strokeWidth="2.6" strokeLinecap="round" />
      <circle cx="22.5" cy="9" r="3" fill="#2370cd" stroke="#fff" strokeWidth="2.2" />
      <circle cx="9.5" cy="23" r="3" fill="#fff" />
    </svg>
  );
}
