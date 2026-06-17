"use client";

import * as React from "react";
import { useSearchParams, useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { TopNav } from "./TopNav";
import { CategoryFilter } from "./CategoryFilter";
import { DiscoverFeed } from "./DiscoverFeed";
import { FeedSkeleton } from "./FeedSkeleton";
import { InterestPicker } from "./InterestPicker";
import { getFeed } from "@/lib/api";
import { labelForCategory } from "@/lib/categories";
import type { CategoryKey } from "@/lib/types";

export function FeedView() {
  const params = useSearchParams();
  const router = useRouter();

  const tab = (params.get("tab") as "for_you" | "top") || "for_you";
  const category =
    (params.get("category") as CategoryKey | "all") || "all";

  function setParam(key: string, value: string) {
    const sp = new URLSearchParams(params.toString());
    sp.set(key, value);
    router.replace(`/?${sp.toString()}`, { scroll: false });
  }

  const { data, isLoading, isFetching } = useQuery({
    queryKey: ["feed", category, tab],
    queryFn: () => getFeed({ category, tab }),
  });

  return (
    <>
      <TopNav
        tab={tab}
        category={category}
        onTab={(t) => setParam("tab", t)}
        onCategory={(c) => setParam("category", c)}
      />

      <main className="mx-auto max-w-[1320px] px-4 py-8 sm:px-6">
        {/* Section heading */}
        <div className="mb-6 flex flex-col gap-4">
          <div className="flex items-end justify-between gap-4">
            <div>
              <h1 className="font-serif text-3xl font-light tracking-tight text-fg sm:text-4xl">
                {category === "all"
                  ? tab === "top"
                    ? "Top stories"
                    : "For you"
                  : labelForCategory(category)}
              </h1>
              <p className="mt-1.5 text-sm text-muted">
                AI-synthesized from across the web, every claim cited.
              </p>
            </div>
          </div>
          <CategoryFilter
            active={category}
            onChange={(c) => setParam("category", c)}
          />
        </div>

        <div className="grid grid-cols-1 gap-8 lg:grid-cols-[1fr_320px]">
          {/* Feed */}
          <div className="min-w-0">
            {isLoading ? (
              <FeedSkeleton />
            ) : (
              <div
                className={
                  isFetching ? "opacity-60 transition-opacity" : "transition-opacity"
                }
              >
                <DiscoverFeed items={data?.items ?? []} />
              </div>
            )}
          </div>

          {/* Right rail */}
          <aside className="hidden lg:block">
            <div className="sticky top-24 space-y-6">
              <InterestPicker />
              <RailFootnote />
            </div>
          </aside>
        </div>
      </main>
    </>
  );
}

function RailFootnote() {
  return (
    <div className="rounded-3xl border border-border bg-card/50 p-5 text-sm leading-relaxed text-muted">
      <p className="font-serif text-base text-fg">How this works</p>
      <p className="mt-2">
        Each story is clustered from many sources, then rewritten with inline
        citations you can hover and verify. Open any story to chat with its
        sources.
      </p>
    </div>
  );
}
