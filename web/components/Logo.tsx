import * as React from "react";

/**
 * Brand mark — a twin "spark" representing fresh, discovered news.
 * Monochrome: uses currentColor, so set the text color (white in the header).
 */
export function Logo({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 32 32"
      className={className}
      fill="currentColor"
      aria-hidden="true"
    >
      {/* main 4-point spark */}
      <path d="M16 2c.55 6.9 2.95 10.85 7.2 12.1.9.27.9 1.66 0 1.93C18.95 17.28 16.55 21.23 16 28.1c-.55-6.87-2.95-10.82-7.2-12.07-.9-.27-.9-1.66 0-1.93C13.05 12.85 15.45 8.9 16 2z" />
      {/* small secondary spark */}
      <path
        d="M26 3.2c.2 2.75 1.18 4.33 2.88 4.83.36.1.36.66 0 .77-1.7.5-2.68 2.08-2.88 4.83-.2-2.75-1.18-4.33-2.88-4.83-.36-.11-.36-.67 0-.77C24.82 7.53 25.8 5.95 26 3.2z"
        opacity="0.6"
      />
    </svg>
  );
}
