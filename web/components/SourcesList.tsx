"use client";

import * as React from "react";
import { Favicon } from "./Favicon";
import { cleanDomain, cn, formatDate } from "@/lib/utils";
import type { Citation, Source } from "@/lib/types";
import { ExternalLink, Library } from "lucide-react";

interface SourcesListProps {
  sources: Source[];
  citations: Citation[];
}

/**
 * Vertical list of source cards for the right sidebar. Each card maps to a
 * citation marker (by source id) and links out to the source.
 */
export function SourcesList({ sources, citations }: SourcesListProps) {
  // marker lookup by source id (a source may back one citation marker)
  const markerBySourceId = React.useMemo(() => {
    const map = new Map<number, number>();
    for (const c of citations) map.set(c.source.id, c.marker);
    return map;
  }, [citations]);

  if (sources.length === 0) return null;

  return (
    <section id="sources" className="scroll-mt-24">
      <div className="mb-4 flex items-center gap-2">
        <Library className="h-4 w-4 text-accent" />
        <h2 className="font-serif text-xl font-light tracking-tight text-fg">
          Sources
        </h2>
        <span className="ml-1 rounded-full bg-hover px-2 py-0.5 text-xs font-medium text-muted">
          {sources.length}
        </span>
      </div>

      <div className="flex flex-col gap-3">
        {sources.map((s) => {
          const marker = markerBySourceId.get(s.id) ?? null;
          const domain = cleanDomain(s.domain);
          return (
            <a
              key={s.id}
              href={s.url}
              target="_blank"
              rel="noopener noreferrer"
              className="group flex gap-3 rounded-lg border border-border bg-card p-4 transition-colors hover:border-accent/40 hover:bg-hover"
            >
              <Favicon domain={domain} favicon={s.favicon} size={28} />
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2">
                  <span className="truncate text-xs font-medium text-muted">
                    {domain}
                  </span>
                  {marker !== null && (
                    <span className="flex h-4 min-w-4 items-center justify-center rounded bg-accent/15 px-1 text-[0.6rem] font-semibold text-accent">
                      {marker}
                    </span>
                  )}
                  <span
                    className={cn(
                      "ml-auto rounded-full px-1.5 py-0.5 text-[0.6rem] font-medium uppercase tracking-wide",
                      s.role === "primary"
                        ? "bg-accent/15 text-accent"
                        : "bg-hover text-muted"
                    )}
                  >
                    {s.role}
                  </span>
                </div>
                <p className="mt-1 line-clamp-2 text-sm font-medium leading-snug text-fg">
                  {s.title}
                </p>
                <div className="mt-1.5 flex items-center gap-2 text-[0.7rem] text-muted">
                  {s.author && <span className="truncate">{s.author}</span>}
                  {s.published_at && <span>· {formatDate(s.published_at)}</span>}
                  <ExternalLink className="ml-auto h-3 w-3 opacity-0 transition-opacity group-hover:opacity-100" />
                </div>
              </div>
            </a>
          );
        })}
      </div>
    </section>
  );
}
