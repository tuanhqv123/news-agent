"use client";

import { Favicon } from "./Favicon";
import { cleanDomain } from "@/lib/utils";
import type { Source } from "@/lib/types";

interface SourceStripProps {
  sources: Source[];
  /** How many overlapping favicons to show before the pill. */
  max?: number;
}

/**
 * Compact source indicator: a stack of overlapping favicons plus a
 * "+N sources" pill that anchor-links to the full Sources list (#sources).
 * On mobile (where the sidebar is hidden) this is the only source affordance.
 */
export function SourceStrip({ sources, max = 5 }: SourceStripProps) {
  if (sources.length === 0) return null;

  const shown = sources.slice(0, max);

  return (
    <div className="flex items-center gap-3">
      <div className="flex items-center">
        {shown.map((s, i) => {
          const domain = cleanDomain(s.domain);
          return (
            <span
              key={s.id}
              className="-ml-2 flex h-7 w-7 items-center justify-center rounded-full border border-border bg-card first:ml-0"
              style={{ zIndex: shown.length - i }}
              title={domain}
            >
              <Favicon domain={domain} favicon={s.favicon} size={16} />
            </span>
          );
        })}
      </div>
      <a
        href="#sources"
        className="inline-flex items-center rounded-full border border-border bg-card px-3 py-1.5 text-xs font-medium text-muted transition-colors hover:border-accent/40 hover:bg-hover hover:text-fg"
      >
        +{sources.length} sources
      </a>
    </div>
  );
}
