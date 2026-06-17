"use client";

import * as React from "react";
import Link from "next/link";
import { ArrowLeft, Clock, Share2, Check } from "lucide-react";
import { CitedMarkdown } from "./CitedMarkdown";
import { SourcesList } from "./SourcesList";
import { SourceStrip } from "./SourceStrip";
import { ChatPanel } from "./ChatPanel";
import { ThemeToggle } from "./TopNav";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { iconForCategory, labelForCategory } from "@/lib/categories";
import { formatDate } from "@/lib/utils";
import type { PostDetail } from "@/lib/types";

export function StoryView({ post }: { post: PostDetail }) {
  const [copied, setCopied] = React.useState(false);
  const Icon = iconForCategory(post.category);

  function share() {
    if (typeof window === "undefined") return;
    const url = window.location.href;
    if (navigator.share) {
      navigator.share({ title: post.title, url }).catch(() => {});
    } else {
      navigator.clipboard?.writeText(url).then(() => {
        setCopied(true);
        setTimeout(() => setCopied(false), 1600);
      });
    }
  }

  return (
    <article className="pb-24">
      {/* Top bar */}
      <div className="sticky top-0 z-40 border-b border-border/70 bg-bg/80 backdrop-blur-xl">
        <div className="mx-auto flex h-16 max-w-[1120px] items-center justify-between gap-4 px-4 sm:px-6">
          <Link
            href="/"
            className="inline-flex items-center gap-2 text-sm font-medium text-muted transition-colors hover:text-fg"
          >
            <ArrowLeft className="h-4 w-4" /> Discover
          </Link>
          <div className="flex items-center gap-2">
            <ThemeToggle />
            <Button variant="subtle" size="sm" onClick={share}>
              {copied ? (
                <>
                  <Check className="h-4 w-4 text-accent" /> Copied
                </>
              ) : (
                <>
                  <Share2 className="h-4 w-4" /> Share
                </>
              )}
            </Button>
          </div>
        </div>
      </div>

      <div className="mx-auto grid max-w-[1120px] grid-cols-1 gap-10 px-4 pt-8 sm:px-6 lg:grid-cols-[minmax(0,760px)_300px]">
        {/* Main article column */}
        <div className="min-w-0">
        {/* Header */}
        <header className="animate-fade-up">
          <Link
            href={`/?category=${post.category}`}
            className="inline-flex"
          >
            <Badge className="mb-4 border border-border bg-card text-muted transition-colors hover:text-accent">
              <Icon className="h-3 w-3 text-accent" />
              {labelForCategory(post.category)}
            </Badge>
          </Link>

          <h1 className="font-serif text-[2.1rem] font-light leading-[1.1] tracking-tight text-fg sm:text-[2.85rem]">
            {post.title}
          </h1>

          <p className="mt-4 font-serif text-lg leading-relaxed text-muted sm:text-xl">
            {post.dek}
          </p>

          <div className="mt-5 flex flex-wrap items-center gap-x-4 gap-y-2 text-sm text-muted">
            <span className="inline-flex items-center gap-1.5">
              <Clock className="h-4 w-4" /> {post.reading_time} min read
            </span>
            <span>· {formatDate(post.published_at)}</span>
            {post.model_used && (
              <span className="rounded-full border border-border bg-card px-2 py-0.5 font-mono text-[0.7rem]">
                {post.model_used}
              </span>
            )}
          </div>
        </header>

        {/* Hero */}
        {post.hero?.url && (
          <figure className="mt-7 animate-fade-up overflow-hidden rounded-lg border border-border">
            <HeroImage url={post.hero.url} alt={post.hero.caption || post.title} />
          </figure>
        )}

        {/* Compact source strip (favicons + "+N sources" pill). On mobile this is
            the only source indicator since the sidebar is hidden. */}
        <div className="mt-6 animate-fade-up">
          <SourceStrip sources={post.sources} />
        </div>

        {/* Body */}
        <div className="mt-8 animate-fade-up">
          <CitedMarkdown
            markdown={post.body_markdown}
            citations={post.citations}
          />
        </div>
        </div>

        {/* Right sidebar — full sources list, sticky on large screens */}
        <aside className="hidden lg:block">
          <div className="sticky top-24">
            <SourcesList
              sources={post.sources}
              citations={post.citations}
            />
          </div>
        </aside>
      </div>

      {/* Sticky "talk to this article" composer, pinned to the viewport bottom */}
      <ChatPanel slug={post.slug} title={post.title} />
    </article>
  );
}

function HeroImage({ url, alt }: { url: string; alt: string }) {
  const [failed, setFailed] = React.useState(false);
  if (failed) {
    return (
      <div className="grain-bg flex aspect-[16/9] w-full items-center justify-center bg-hover">
        <span className="font-serif text-3xl text-border">◆</span>
      </div>
    );
  }
  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src={url}
      alt={alt}
      onError={() => setFailed(true)}
      className="aspect-[16/9] w-full object-cover"
    />
  );
}
