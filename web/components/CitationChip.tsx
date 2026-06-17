"use client";

import * as React from "react";
import {
  HoverCard,
  HoverCardContent,
  HoverCardTrigger,
} from "@/components/ui/hover-card";
import { Favicon } from "./Favicon";
import { cleanDomain, formatDate } from "@/lib/utils";
import type { Citation } from "@/lib/types";
import { ExternalLink } from "lucide-react";

interface CitationChipProps {
  citation: Citation;
}

/**
 * Inline turquoise citation chip [n].
 * Hover -> preview card (favicon + title + domain + snippet).
 * Click -> open the source in a new tab.
 */
export function CitationChip({ citation }: CitationChipProps) {
  const { marker, source, supporting_quote } = citation;
  const domain = cleanDomain(source.domain);

  return (
    <HoverCard openDelay={80} closeDelay={80}>
      <HoverCardTrigger asChild>
        <a
          href={source.url}
          target="_blank"
          rel="noopener noreferrer"
          className="mx-0.5 inline-flex h-[1.15em] min-w-[1.15em] -translate-y-[0.15em] items-center justify-center rounded-[0.4em] bg-accent/15 px-[0.3em] align-baseline text-[0.7em] font-semibold leading-none text-accent no-underline"
          aria-label={`Source ${marker}: ${source.title}`}
        >
          {marker}
        </a>
      </HoverCardTrigger>
      <HoverCardContent className="w-80">
        <div className="flex items-center gap-2">
          <Favicon domain={domain} favicon={source.favicon} size={18} />
          <span className="truncate text-xs font-medium text-muted">
            {domain}
          </span>
          <span className="ml-auto flex h-5 w-5 items-center justify-center rounded-md bg-accent/15 text-[0.65rem] font-semibold text-accent">
            {marker}
          </span>
        </div>
        <p className="mt-2 font-serif text-[0.95rem] font-medium leading-snug text-fg">
          {source.title}
        </p>
        {supporting_quote && (
          <p className="mt-2 border-l-2 border-accent/40 pl-2.5 text-xs italic leading-relaxed text-muted">
            &ldquo;{supporting_quote}&rdquo;
          </p>
        )}
        <div className="mt-3 flex items-center justify-between text-[0.7rem] text-muted">
          <span>{formatDate(source.published_at)}</span>
          <span className="inline-flex items-center gap-1 text-accent">
            Open source <ExternalLink className="h-3 w-3" />
          </span>
        </div>
      </HoverCardContent>
    </HoverCard>
  );
}
