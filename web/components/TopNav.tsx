"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { ChevronDown, Share2, Check, Sun, Moon } from "lucide-react";
import { Logo } from "@/components/Logo";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { CATEGORIES, iconForCategory } from "@/lib/categories";
import { cn } from "@/lib/utils";
import type { CategoryKey } from "@/lib/types";

interface TopNavProps {
  tab: "for_you" | "top";
  category: CategoryKey | "all";
  onTab: (t: "for_you" | "top") => void;
  onCategory: (c: CategoryKey | "all") => void;
}

export function TopNav({ tab, category, onTab, onCategory }: TopNavProps) {
  const router = useRouter();
  const params = useSearchParams();
  const [copied, setCopied] = React.useState(false);

  function share() {
    if (typeof window === "undefined") return;
    const url = window.location.href;
    if (navigator.share) {
      navigator.share({ title: "Discover", url }).catch(() => {});
    } else {
      navigator.clipboard?.writeText(url).then(() => {
        setCopied(true);
        setTimeout(() => setCopied(false), 1600);
      });
    }
  }

  function go(t: "for_you" | "top") {
    onTab(t);
    const sp = new URLSearchParams(params.toString());
    sp.set("tab", t);
    router.replace(`/?${sp.toString()}`, { scroll: false });
  }

  const TopicIcon = iconForCategory(category);

  return (
    <header className="sticky top-0 z-40 border-b border-border/70 bg-bg/80 backdrop-blur-xl">
      <div className="mx-auto flex h-16 max-w-[1320px] items-center gap-4 px-4 sm:px-6">
        {/* Brand */}
        <Link href="/" className="group flex items-center gap-2.5">
          <Logo className="h-7 w-7 text-fg" />
          <span className="font-serif text-xl font-medium tracking-tight text-fg">
            Discover
          </span>
        </Link>

        {/* Tabs */}
        <nav className="ml-2 hidden items-center gap-1 sm:flex">
          <TabButton active={tab === "for_you"} onClick={() => go("for_you")}>
            For You
          </TabButton>
          <TabButton active={tab === "top"} onClick={() => go("top")}>
            Top
          </TabButton>

          {/* Topics dropdown */}
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <button
                className={cn(
                  "ml-1 inline-flex items-center gap-1.5 rounded-full px-3.5 py-2 text-sm font-medium transition-colors",
                  category !== "all"
                    ? "text-accent"
                    : "text-muted hover:text-fg"
                )}
              >
                <TopicIcon className="h-4 w-4" />
                {category === "all" ? "Topics" : topicLabel(category)}
                <ChevronDown className="h-3.5 w-3.5 opacity-70" />
              </button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="start">
              <DropdownMenuLabel>Browse topics</DropdownMenuLabel>
              <DropdownMenuItem onSelect={() => onCategory("all")}>
                <span className="flex-1">All topics</span>
                {category === "all" && (
                  <Check className="h-4 w-4 text-accent" />
                )}
              </DropdownMenuItem>
              <DropdownMenuSeparator />
              {CATEGORIES.map((c) => {
                const Icon = iconForCategory(c.key);
                return (
                  <DropdownMenuItem
                    key={c.key}
                    onSelect={() => onCategory(c.key)}
                  >
                    <Icon className="h-4 w-4 text-muted" />
                    <span className="flex-1">{c.label}</span>
                    {category === c.key && (
                      <Check className="h-4 w-4 text-accent" />
                    )}
                  </DropdownMenuItem>
                );
              })}
            </DropdownMenuContent>
          </DropdownMenu>
        </nav>

        <div className="flex-1" />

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
    </header>
  );
}

export function ThemeToggle() {
  const [isDark, setIsDark] = React.useState(false);
  const [mounted, setMounted] = React.useState(false);

  React.useEffect(() => {
    setMounted(true);
    setIsDark(document.documentElement.classList.contains("dark"));
  }, []);

  function toggle() {
    const next = !isDark;
    setIsDark(next);
    const root = document.documentElement;
    if (next) {
      root.classList.add("dark");
      try {
        localStorage.setItem("theme", "dark");
      } catch {}
    } else {
      root.classList.remove("dark");
      try {
        localStorage.setItem("theme", "light");
      } catch {}
    }
  }

  return (
    <button
      type="button"
      onClick={toggle}
      aria-label={isDark ? "Switch to light theme" : "Switch to dark theme"}
      title={isDark ? "Light mode" : "Dark mode"}
      className="inline-flex h-9 w-9 items-center justify-center rounded-full border border-border bg-card text-muted transition-colors hover:bg-hover hover:text-fg"
    >
      {mounted && isDark ? (
        <Sun className="h-4 w-4" />
      ) : (
        <Moon className="h-4 w-4" />
      )}
    </button>
  );
}

function topicLabel(key: CategoryKey) {
  return CATEGORIES.find((c) => c.key === key)?.label ?? "Topics";
}

function TabButton({
  active,
  onClick,
  children,
}: {
  active: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      onClick={onClick}
      className={cn(
        "relative rounded-full px-3.5 py-2 text-sm font-medium transition-colors",
        active ? "text-fg" : "text-muted hover:text-fg"
      )}
    >
      {children}
      {active && (
        <span className="absolute inset-x-3 -bottom-[1px] h-0.5 rounded-full bg-accent" />
      )}
    </button>
  );
}
