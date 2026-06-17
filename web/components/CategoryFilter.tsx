"use client";

import { CATEGORIES, iconForCategory } from "@/lib/categories";
import { cn } from "@/lib/utils";
import type { CategoryKey } from "@/lib/types";
import { LayoutGrid } from "lucide-react";

interface CategoryFilterProps {
  active: CategoryKey | "all";
  onChange: (c: CategoryKey | "all") => void;
}

export function CategoryFilter({ active, onChange }: CategoryFilterProps) {
  return (
    <div className="no-scrollbar -mx-1 flex items-center gap-2 overflow-x-auto px-1 pb-1">
      <Chip
        active={active === "all"}
        onClick={() => onChange("all")}
        Icon={LayoutGrid}
        label="All"
      />
      {CATEGORIES.map((c) => (
        <Chip
          key={c.key}
          active={active === c.key}
          onClick={() => onChange(c.key)}
          Icon={iconForCategory(c.key)}
          label={c.label}
        />
      ))}
    </div>
  );
}

function Chip({
  active,
  onClick,
  Icon,
  label,
}: {
  active: boolean;
  onClick: () => void;
  Icon: React.ComponentType<{ className?: string }>;
  label: string;
}) {
  return (
    <button
      onClick={onClick}
      className={cn(
        "inline-flex shrink-0 items-center gap-1.5 rounded-full border px-3.5 py-1.5 text-sm font-medium transition-all",
        active
          ? "border-accent/50 bg-accent/15 text-accent"
          : "border-border bg-card text-muted hover:bg-hover hover:text-fg"
      )}
    >
      <Icon className="h-3.5 w-3.5" />
      {label}
    </button>
  );
}
