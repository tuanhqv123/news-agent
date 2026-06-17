"use client";

import * as React from "react";
import { faviconFor, cleanDomain } from "@/lib/utils";
import { cn } from "@/lib/utils";

interface FaviconProps {
  domain?: string | null;
  favicon?: string | null;
  size?: number;
  className?: string;
  alt?: string;
}

/** Source favicon with graceful fallback to a domain initial. */
export function Favicon({
  domain,
  favicon,
  size = 20,
  className,
  alt,
}: FaviconProps) {
  const [failed, setFailed] = React.useState(false);
  const src = faviconFor(domain, favicon);
  const d = cleanDomain(domain);

  if (failed || !src) {
    return (
      <span
        className={cn(
          "flex items-center justify-center rounded-full bg-hover text-[0.6rem] font-semibold uppercase text-muted ring-1 ring-border",
          className
        )}
        style={{ width: size, height: size }}
        aria-hidden
      >
        {d.charAt(0) || "?"}
      </span>
    );
  }

  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src={src}
      alt={alt ?? d}
      width={size}
      height={size}
      loading="lazy"
      onError={() => setFailed(true)}
      className={cn(
        "rounded-full bg-bg object-cover ring-1 ring-border",
        className
      )}
      style={{ width: size, height: size }}
    />
  );
}
