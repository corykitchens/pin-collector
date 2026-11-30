/**
 * Gallery filters live in the URL so Back, refresh and shared links restore the view
 * (requirements 6.1). Pure functions: covered by filters.test.ts.
 */

import type { PinFilters, PinSort } from "@/api/types";

export const LIST_KEYS = ["category_id", "theme_id", "artist_id", "location_id", "event_id", "display_id"] as const;
export const FLAG_KEYS = ["unassigned", "no_artist", "no_category", "needs_photo"] as const;
export type ListKey = (typeof LIST_KEYS)[number];
export type FlagKey = (typeof FLAG_KEYS)[number];

const SORTS: PinSort[] = ["recent", "acquired", "name", "artist", "category", "relevance"];

export const FLAG_LABELS: Record<FlagKey, string> = {
  unassigned: "Unassigned display",
  no_artist: "No artist",
  no_category: "No category",
  needs_photo: "Needs photo",
};

export const SORT_LABELS: Record<PinSort, string> = {
  recent: "Recently added",
  acquired: "Acquisition date",
  name: "Name",
  artist: "Artist",
  category: "Category",
  relevance: "Best match",
};

export function filtersFromParams(params: URLSearchParams): PinFilters {
  const f: PinFilters = {};
  const q = params.get("q")?.trim();
  if (q) f.q = q;
  for (const key of LIST_KEYS) {
    const values = params.getAll(key).filter(Boolean);
    if (values.length) f[key] = values;
  }
  for (const key of FLAG_KEYS) {
    if (params.get(key) === "true") f[key] = true;
  }
  if (params.get("theme_match") === "all") f.theme_match = "all";
  const sort = params.get("sort") as PinSort | null;
  if (sort && SORTS.includes(sort)) f.sort = sort;
  return f;
}

export function paramsFromFilters(f: PinFilters): URLSearchParams {
  const p = new URLSearchParams();
  if (f.q) p.set("q", f.q);
  for (const key of LIST_KEYS) f[key]?.forEach((v) => p.append(key, v));
  for (const key of FLAG_KEYS) if (f[key]) p.set(key, "true");
  if (f.theme_match === "all" && f.theme_id?.length) p.set("theme_match", "all");
  if (f.sort) p.set("sort", f.sort);
  return p;
}

/** Number of active filters, not counting search text or sort. */
export function activeFilterCount(f: PinFilters): number {
  return LIST_KEYS.reduce((n, k) => n + (f[k]?.length ?? 0), 0) + FLAG_KEYS.filter((k) => f[k]).length;
}

export function toggleListValue(f: PinFilters, key: ListKey, id: string): PinFilters {
  const current = f[key] ?? [];
  const next = current.includes(id) ? current.filter((v) => v !== id) : [...current, id];
  return { ...f, [key]: next.length ? next : undefined };
}

export function clearFilters(f: PinFilters): PinFilters {
  return { q: f.q, sort: f.sort };
}

/** What the API receives: defaults applied (sort falls back to the device preference). */
export function withDefaults(f: PinFilters, defaultSort: PinSort): PinFilters {
  return { ...f, sort: f.sort ?? (f.q ? "relevance" : defaultSort) };
}
