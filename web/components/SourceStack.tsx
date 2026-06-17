"use client";

import { Favicon } from "./Favicon";
import type { SourcePreview } from "@/lib/types";

interface SourceStackProps {
  sources: SourcePreview[];
  count: number;
  max?: number;
  size?: number;
}

/** Overlapping stack of source favicons + "N sources" label. */
export function SourceStack({
  sources,
  count,
  max = 4,
  size = 22,
}: SourceStackProps) {
  const shown = sources.slice(0, max);
  void count; // count intentionally not shown
  return (
    <div className="flex items-center gap-2">
      <div className="flex items-center">
        {shown.map((s, i) => (
          <span
            key={`${s.domain}-${i}`}
            className="rounded-full ring-2 ring-card"
            style={{ marginLeft: i === 0 ? 0 : -8, zIndex: max - i }}
            title={s.name || s.domain}
          >
            <Favicon domain={s.domain} favicon={s.favicon} size={size} />
          </span>
        ))}
      </div>
    </div>
  );
}
