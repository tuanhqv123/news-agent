"use client";

import * as React from "react";
import { Check, Sparkles } from "lucide-react";
import { Button } from "@/components/ui/button";
import { CATEGORIES, iconForCategory } from "@/lib/categories";
import { saveInterests, loadLocalInterests } from "@/lib/api";
import { cn } from "@/lib/utils";
import type { CategoryKey } from "@/lib/types";

/** "Make it yours" interests widget for the right rail. */
export function InterestPicker() {
  const [selected, setSelected] = React.useState<CategoryKey[]>([]);
  const [saving, setSaving] = React.useState(false);
  const [saved, setSaved] = React.useState(false);

  React.useEffect(() => {
    setSelected(loadLocalInterests());
  }, []);

  function toggle(key: CategoryKey) {
    setSaved(false);
    setSelected((prev) =>
      prev.includes(key) ? prev.filter((k) => k !== key) : [...prev, key]
    );
  }

  async function save() {
    setSaving(true);
    await saveInterests(selected);
    if (typeof window !== "undefined") {
      window.localStorage.setItem("interests", JSON.stringify(selected));
    }
    setSaving(false);
    setSaved(true);
    setTimeout(() => setSaved(false), 2000);
  }

  return (
    <div className="rounded-3xl border border-border bg-card p-5 shadow-card">
      <div className="mb-1 flex items-center gap-2">
        <Sparkles className="h-4 w-4 text-accent" />
        <h3 className="font-serif text-lg font-medium text-fg">Make it yours</h3>
      </div>
      <p className="mb-4 text-sm leading-relaxed text-muted">
        Pick the topics you care about and we&apos;ll tune your feed.
      </p>

      <div className="flex flex-col gap-2">
        {CATEGORIES.map((c) => {
          const Icon = iconForCategory(c.key);
          const on = selected.includes(c.key);
          return (
            <button
              key={c.key}
              onClick={() => toggle(c.key)}
              className={cn(
                "flex items-center gap-3 rounded-2xl border px-3.5 py-2.5 text-left text-sm font-medium transition-all",
                on
                  ? "border-accent/50 bg-accent/10 text-fg"
                  : "border-border bg-bg/40 text-muted hover:bg-hover hover:text-fg"
              )}
            >
              <Icon
                className={cn("h-4 w-4", on ? "text-accent" : "text-muted")}
              />
              <span className="flex-1">{c.label}</span>
              <span
                className={cn(
                  "flex h-5 w-5 items-center justify-center rounded-full border transition-all",
                  on
                    ? "border-accent bg-accent text-bg"
                    : "border-border bg-transparent"
                )}
              >
                {on && <Check className="h-3 w-3" />}
              </span>
            </button>
          );
        })}
      </div>

      <Button
        onClick={save}
        disabled={saving}
        className="mt-4 w-full"
        variant={saved ? "subtle" : "default"}
      >
        {saved ? (
          <>
            <Check className="h-4 w-4 text-accent" /> Saved
          </>
        ) : saving ? (
          "Saving…"
        ) : (
          "Save interests"
        )}
      </Button>
    </div>
  );
}
