import {
  Cpu,
  CircleDollarSign,
  Palette,
  Trophy,
  Tv,
  LayoutGrid,
  type LucideIcon,
} from "lucide-react";
import type { Category, CategoryKey } from "./types";

// Category metadata per CONTRACTS table (key -> label -> lucide icon).
export const CATEGORIES: Category[] = [
  { key: "tech_science", label: "Tech & Science", icon: "cpu" },
  { key: "business", label: "Business", icon: "circle-dollar-sign" },
  { key: "arts_culture", label: "Arts & Culture", icon: "palette" },
  { key: "sports", label: "Sports", icon: "trophy" },
  { key: "entertainment", label: "Entertainment", icon: "tv" },
];

export const CATEGORY_ICONS: Record<string, LucideIcon> = {
  cpu: Cpu,
  "circle-dollar-sign": CircleDollarSign,
  palette: Palette,
  trophy: Trophy,
  tv: Tv,
};

export function iconForCategory(key: CategoryKey | "all"): LucideIcon {
  if (key === "all") return LayoutGrid;
  const cat = CATEGORIES.find((c) => c.key === key);
  return (cat && CATEGORY_ICONS[cat.icon]) || LayoutGrid;
}

export function labelForCategory(key: CategoryKey | "all"): string {
  if (key === "all") return "For You";
  return CATEGORIES.find((c) => c.key === key)?.label ?? key;
}
