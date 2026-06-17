"use client";

import { StoryCard } from "./StoryCard";
import type { FeedCard } from "@/lib/types";
import { Newspaper } from "lucide-react";

/**
 * Editorial feed: 1 wide hero followed by an even 2-column grid, repeating in
 * chunks for longer feeds (no odd 3-up gaps).
 */
export function DiscoverFeed({ items }: { items: FeedCard[] }) {
  if (items.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center rounded-3xl border border-dashed border-border bg-card/40 py-24 text-center">
        <Newspaper className="mb-3 h-8 w-8 text-muted" />
        <p className="font-serif text-xl text-fg">Nothing here yet</p>
        <p className="mt-1 text-sm text-muted">
          No stories in this topic right now. Try another.
        </p>
      </div>
    );
  }

  const blocks = chunk(items);

  return (
    <div className="space-y-10">
      {blocks.map((block, bi) => (
        <FeedBlock key={bi} cards={block} offset={bi * 7} />
      ))}
    </div>
  );
}

function FeedBlock({ cards, offset }: { cards: FeedCard[]; offset: number }) {
  const [hero, ...rest] = cards;

  return (
    <div className="space-y-6">
      {hero && <StoryCard card={hero} variant="hero" index={offset} />}

      {rest.length > 0 && (
        <div className="grid grid-cols-1 gap-5 sm:grid-cols-2">
          {rest.map((c, i) => (
            <StoryCard
              key={c.slug}
              card={c}
              variant="default"
              index={offset + 1 + i}
            />
          ))}
        </div>
      )}
    </div>
  );
}

/** Split into blocks of 5 (1 wide hero + a 2-column grid of the rest). */
function chunk(items: FeedCard[]): FeedCard[][] {
  const out: FeedCard[][] = [];
  for (let i = 0; i < items.length; i += 5) {
    out.push(items.slice(i, i + 5));
  }
  return out;
}
