"use client";

import * as React from "react";
import Link from "next/link";
import { Heart, MoreHorizontal, Clock } from "lucide-react";
import { SourceStack } from "./SourceStack";
import { Badge } from "@/components/ui/badge";
import { iconForCategory, labelForCategory } from "@/lib/categories";
import { cn, timeAgo } from "@/lib/utils";
import type { FeedCard } from "@/lib/types";

type Variant = "hero" | "default" | "feature";

interface StoryCardProps {
  card: FeedCard;
  variant?: Variant;
  index?: number;
}

export function StoryCard({ card, variant = "default", index = 0 }: StoryCardProps) {
  const [liked, setLiked] = React.useState(false);
  const Icon = iconForCategory(card.category);
  const href = `/p/${card.slug}`;
  const delay = `${Math.min(index * 55, 500)}ms`;

  const CategoryTag = (
    <Badge className="border border-border/80 bg-bg/60 text-muted backdrop-blur">
      <Icon className="h-3 w-3 text-accent" />
      {labelForCategory(card.category)}
    </Badge>
  );

  const Footer = (
    <div className="mt-auto flex items-center justify-between gap-2 pt-3">
      <SourceStack sources={card.sources_preview} count={card.source_count} />
      <div className="flex items-center gap-0.5">
        <button
          aria-label="Like"
          onClick={(e) => {
            e.preventDefault();
            setLiked((v) => !v);
          }}
          className="rounded-full p-1.5 text-muted transition-colors hover:bg-hover hover:text-fg"
        >
          <Heart
            className={cn(
              "h-4 w-4 transition-all",
              liked && "fill-accent text-accent scale-110"
            )}
          />
        </button>
        <button
          aria-label="More"
          onClick={(e) => e.preventDefault()}
          className="rounded-full p-1.5 text-muted transition-colors hover:bg-hover hover:text-fg"
        >
          <MoreHorizontal className="h-4 w-4" />
        </button>
      </div>
    </div>
  );

  // ---- HERO: wide, image left or background, large serif headline ----
  if (variant === "hero") {
    return (
      <Link
        href={href}
        style={{ animationDelay: delay }}
        className="group relative flex animate-fade-up flex-col overflow-hidden rounded-lg border border-border bg-card shadow-card transition-all duration-300 hover:border-accent/40 hover:bg-hover hover:shadow-card-hover md:flex-row"
      >
        <div className="relative h-56 w-full overflow-hidden md:h-auto md:w-[52%]">
          <CardImage src={card.hero_image} alt={card.title} />
          <div className="absolute left-4 top-4">{CategoryTag}</div>
        </div>
        <div className="flex flex-1 flex-col p-6 md:p-8">
          <span className="mb-2 flex items-center gap-1.5 text-xs font-medium text-muted">
            <Clock className="h-3.5 w-3.5" /> {timeAgo(card.published_at)} ·{" "}
            {card.reading_time} min read
          </span>
          <h2 className="font-serif text-[1.7rem] font-light leading-[1.12] tracking-tight text-fg transition-colors group-hover:text-fg md:text-[2.1rem]">
            {card.title}
          </h2>
          <p className="mt-3 line-clamp-3 text-[0.95rem] leading-relaxed text-muted">
            {card.dek}
          </p>
          {Footer}
        </div>
      </Link>
    );
  }

  // ---- FEATURE: horizontal row, thumbnail right ----
  if (variant === "feature") {
    return (
      <Link
        href={href}
        style={{ animationDelay: delay }}
        className="group flex animate-fade-up gap-4 overflow-hidden rounded-lg border border-border bg-card p-4 shadow-card transition-all duration-300 hover:border-accent/40 hover:bg-hover hover:shadow-card-hover sm:gap-5 sm:p-5"
      >
        <div className="flex min-w-0 flex-1 flex-col">
          <div className="mb-2">{CategoryTag}</div>
          <h3 className="font-serif text-xl font-normal leading-snug tracking-tight text-fg sm:text-[1.4rem]">
            {card.title}
          </h3>
          <p className="mt-2 line-clamp-2 text-sm leading-relaxed text-muted">
            {card.dek}
          </p>
          {Footer}
        </div>
        <div className="relative hidden h-28 w-40 shrink-0 overflow-hidden rounded-md sm:block md:h-32 md:w-48">
          <CardImage src={card.hero_image} alt={card.title} />
        </div>
      </Link>
    );
  }

  // ---- DEFAULT: vertical card ----
  return (
    <Link
      href={href}
      style={{ animationDelay: delay }}
      className="group flex animate-fade-up flex-col overflow-hidden rounded-lg border border-border bg-card shadow-card transition-all duration-300 hover:border-accent/40 hover:bg-hover hover:shadow-card-hover"
    >
      <div className="relative aspect-[16/10] w-full overflow-hidden">
        <CardImage src={card.hero_image} alt={card.title} />
        <div className="absolute left-3 top-3">{CategoryTag}</div>
      </div>
      <div className="flex flex-1 flex-col p-5">
        <h3 className="font-serif text-[1.35rem] font-normal leading-[1.18] tracking-tight text-fg">
          {card.title}
        </h3>
        <p className="mt-2 line-clamp-2 text-sm leading-relaxed text-muted">
          {card.dek}
        </p>
        {Footer}
      </div>
    </Link>
  );
}

function CardImage({ src, alt }: { src: string | null; alt: string }) {
  const [failed, setFailed] = React.useState(false);
  if (!src || failed) {
    return (
      <div className="grain-bg flex h-full w-full items-center justify-center bg-hover">
        <span className="font-serif text-2xl text-border">◆</span>
      </div>
    );
  }
  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src={src}
      alt={alt}
      loading="lazy"
      onError={() => setFailed(true)}
      className="h-full w-full object-cover transition-transform duration-500 group-hover:scale-[1.04]"
    />
  );
}
