/** Per-device preferences in localStorage (requirements 7.8). Storage can be unavailable. */

import { useCallback, useEffect, useSyncExternalStore } from "react";

export type Theme = "light" | "dark" | "system";
export type GalleryLayout = "cards" | "compact";
export type PinSortKey = "recent" | "acquired" | "name" | "artist" | "category";

const KEYS = { theme: "pc.theme", layout: "pc.layout", sort: "pc.sort" } as const;
const listeners = new Set<() => void>();

function read(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

function write(key: string, value: string): void {
  try {
    localStorage.setItem(key, value);
  } catch {
    /* private mode etc. — keep working with defaults */
  }
  listeners.forEach((l) => l());
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

function usePref<T extends string>(key: string, fallback: () => T, allowed: readonly T[]) {
  const value = useSyncExternalStore(subscribe, () => read(key));
  const current = (value && (allowed as readonly string[]).includes(value) ? value : fallback()) as T;
  const set = useCallback((v: T) => write(key, v), [key]);
  return [current, set] as const;
}

const isNarrow = () => typeof window !== "undefined" && window.matchMedia("(max-width: 640px)").matches;

export const useTheme = () => usePref<Theme>(KEYS.theme, () => "system", ["light", "dark", "system"]);

/** Default: compact grid on phones, cards on larger screens. */
export const useGalleryLayout = () =>
  usePref<GalleryLayout>(KEYS.layout, () => (isNarrow() ? "compact" : "cards"), ["cards", "compact"]);

export const useDefaultSort = () =>
  usePref<PinSortKey>(KEYS.sort, () => "recent", ["recent", "acquired", "name", "artist", "category"]);

/** Keeps the `dark` class on <html> in sync with the preference and the system setting. */
export function useApplyTheme() {
  const [theme] = useTheme();
  useEffect(() => {
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    const apply = () => {
      const dark = theme === "dark" || (theme === "system" && media.matches);
      document.documentElement.classList.toggle("dark", dark);
    };
    apply();
    media.addEventListener("change", apply);
    return () => media.removeEventListener("change", apply);
  }, [theme]);
}
