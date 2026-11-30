/** Collection gallery: "do I already own this?" (requirements 7.2). */

import { ArrowUpDown, CheckSquare, Download, Grid3x3, LayoutGrid, Plus, Search, SearchX, SlidersHorizontal, X } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router";

import { errorMessage } from "@/api/http";
import { fetchMatchingIds, usePinList } from "@/api/queries";
import type { PinFilters, PinSort } from "@/api/types";
import { PinGrid, type Selection } from "@/components/pin-card";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, EmptyState, ErrorNote, PageSpinner } from "@/components/ui/misc";
import { useDefaultSort, useGalleryLayout } from "@/lib/preferences";
import { cn } from "@/lib/utils";
import { CSV_URL } from "@/features/settings/data-section";

import { Notice } from "@/features/manage/shared";

import { BulkEditDialog } from "./bulk-edit";
import { ActiveFilterChips, CategoryChips, FilterDrawer } from "./filter-drawer";
import { activeFilterCount, filtersFromParams, paramsFromFilters, SORT_LABELS, withDefaults } from "./filters";

const SORT_OPTIONS: PinSort[] = ["recent", "acquired", "name", "artist", "category"];

export function GalleryPage() {
  const [params, setParams] = useSearchParams();
  const filters = useMemo(() => filtersFromParams(params), [params]);
  const [defaultSort] = useDefaultSort();
  const [layout, setLayout] = useGalleryLayout();
  const [drawerOpen, setDrawerOpen] = useState(false);

  // Search box: typed text updates the URL after a short pause.
  const [text, setText] = useState(filters.q ?? "");
  useEffect(() => setText(filters.q ?? ""), [filters.q]);
  const update = useCallback(
    (next: PinFilters) => setParams(paramsFromFilters(next), { replace: true, preventScrollReset: true }),
    [setParams],
  );
  useEffect(() => {
    const t = setTimeout(() => {
      if ((filters.q ?? "") !== text.trim()) update({ ...filters, q: text.trim() || undefined });
    }, 250);
    return () => clearTimeout(t);
  }, [text, filters, update]);

  const query = usePinList(withDefaults(filters, defaultSort));
  const pins = useMemo(() => query.data?.pages.flatMap((p) => p.items) ?? [], [query.data]);
  const total = query.data?.pages[0]?.total ?? 0;
  const count = activeFilterCount(filters);
  const effectiveSort = withDefaults(filters, defaultSort).sort!;
  const loadMore = useCallback(() => {
    if (query.hasNextPage && !query.isFetchingNextPage) void query.fetchNextPage();
  }, [query]);

  // Bulk selection (requirements 7.7). The selection survives filter changes, so a set can be
  // built from several searches.
  const [selecting, setSelecting] = useState(false);
  const [selected, setSelected] = useState<Set<string>>(() => new Set());
  const [bulkOpen, setBulkOpen] = useState(false);
  const [selectingAll, setSelectingAll] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const dismissNotice = useCallback(() => setNotice(null), []);
  const toggle = useCallback(
    (id: string) =>
      setSelected((prev) => {
        const next = new Set(prev);
        if (next.has(id)) next.delete(id);
        else next.add(id);
        return next;
      }),
    [],
  );
  const selection: Selection | undefined = useMemo(
    () => (selecting ? { ids: selected, toggle } : undefined),
    [selecting, selected, toggle],
  );
  const stopSelecting = () => {
    setSelecting(false);
    setSelected(new Set());
  };
  const selectAll = async () => {
    setSelectingAll(true);
    try {
      const r = await fetchMatchingIds(withDefaults(filters, defaultSort));
      setSelected((prev) => new Set([...prev, ...r.ids]));
      if (r.total > r.ids.length) setNotice(`Selected the first ${r.ids.length} of ${r.total}. Bulk edits work on up to 500 pins at a time.`);
    } catch (e) {
      setNotice(errorMessage(e));
    } finally {
      setSelectingAll(false);
    }
  };

  return (
    <div className={cn("space-y-3", selecting && "pb-20")}>
      <div className="flex items-center justify-between gap-3">
        <h1 className="text-2xl font-bold tracking-tight">My Collection</h1>
        <Link to="/add" className={cn(buttonVariants({ size: "sm" }), "hidden md:inline-flex")}>
          <Plus /> Add pin
        </Link>
      </div>

      {/* Search stays pinned while scrolling. */}
      <div className="sticky top-0 z-20 -mx-4 space-y-2 bg-background/95 px-4 pb-2 pt-1 backdrop-blur">
        <div className="flex gap-2">
          <label className="relative flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
            <input
              type="search"
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder="Search pins, artists, themes, places…"
              enterKeyHint="search"
              className="h-11 w-full rounded-lg border border-input bg-card pl-9 pr-9 text-base outline-none focus-visible:ring-2 focus-visible:ring-ring sm:text-sm"
            />
            {text && (
              <button
                type="button"
                aria-label="Clear search"
                onClick={() => setText("")}
                className="absolute right-2 top-1/2 -translate-y-1/2 rounded p-1 text-muted-foreground hover:bg-muted"
              >
                <X className="size-4" />
              </button>
            )}
          </label>
          <button
            type="button"
            onClick={() => setDrawerOpen(true)}
            className={cn(buttonVariants({ variant: "outline" }), "relative h-11 px-3")}
            aria-label="Filters"
          >
            <SlidersHorizontal />
            <span className="hidden sm:inline">Filters</span>
            {count > 0 && (
              <span className="absolute -right-1.5 -top-1.5 flex size-5 items-center justify-center rounded-full bg-primary text-[10px] font-bold text-primary-foreground">
                {count}
              </span>
            )}
          </button>
        </div>
        <CategoryChips filters={filters} onChange={update} />
      </div>

      <ActiveFilterChips filters={filters} onChange={update} />
      <Notice text={notice} onDismiss={dismissNotice} />
      {selecting && (
        <p className="rounded-lg bg-primary-soft px-3 py-2 text-sm text-primary">
          Tap pins to select them, or use “All” for everything matching the current search and filters.
        </p>
      )}

      <div className="flex items-center justify-between gap-2 text-sm">
        <label className="inline-flex items-center gap-1.5 text-muted-foreground">
          <ArrowUpDown className="size-4" />
          <select
            value={effectiveSort}
            onChange={(e) => update({ ...filters, sort: e.target.value as PinSort })}
            className="bg-transparent font-medium text-foreground outline-none"
            aria-label="Sort"
          >
            {filters.q && <option value="relevance">{SORT_LABELS.relevance}</option>}
            {SORT_OPTIONS.map((s) => (
              <option key={s} value={s}>
                {SORT_LABELS[s]}
              </option>
            ))}
          </select>
        </label>
        <div className="flex items-center gap-2">
          <span className="text-muted-foreground">
            {query.isSuccess ? `${total} ${total === 1 ? "pin" : "pins"}` : ""}
          </span>
          {query.isSuccess && total > 0 && !selecting && (
            <button
              type="button"
              onClick={() => setSelecting(true)}
              className="rounded p-1 text-muted-foreground hover:bg-muted hover:text-foreground"
              aria-label="Select pins to edit together"
              title="Select pins to edit together"
            >
              <CheckSquare className="size-4" />
            </button>
          )}
          {query.isSuccess && total > 0 && (
            <a
              href={`${CSV_URL}?${paramsFromFilters(withDefaults(filters, defaultSort))}`}
              download
              className="rounded p-1 text-muted-foreground hover:bg-muted hover:text-foreground"
              aria-label={`Export ${total === 1 ? "this pin" : `these ${total} pins`} as CSV`}
              title="Export these pins as CSV"
            >
              <Download className="size-4" />
            </a>
          )}
          <div className="inline-flex rounded-md border bg-card p-0.5">
            {(
              [
                ["cards", LayoutGrid, "Cards"],
                ["compact", Grid3x3, "Compact grid"],
              ] as const
            ).map(([value, Icon, label]) => (
              <button
                key={value}
                type="button"
                aria-label={label}
                aria-pressed={layout === value}
                onClick={() => setLayout(value)}
                className={cn("rounded p-1.5", layout === value ? "bg-primary-soft text-primary" : "text-muted-foreground")}
              >
                <Icon className="size-4" />
              </button>
            ))}
          </div>
        </div>
      </div>

      {query.isPending ? (
        <PageSpinner />
      ) : query.isError ? (
        <ErrorNote>{errorMessage(query.error)}</ErrorNote>
      ) : pins.length === 0 ? (
        <Card>
          {filters.q || count ? (
            <EmptyState icon={<SearchX />} title="No pins match">
              Not in the collection yet — or try fewer filters.
            </EmptyState>
          ) : (
            <EmptyState icon={<Plus />} title="No pins yet">
              <Link to="/add" className="text-primary underline">
                Add your first pin
              </Link>
            </EmptyState>
          )}
        </Card>
      ) : (
        <div className={cn(query.isPlaceholderData && "opacity-60 transition-opacity")}>
          <PinGrid
            pins={pins}
            layout={layout}
            hasMore={!!query.hasNextPage}
            loadingMore={query.isFetchingNextPage}
            onLoadMore={loadMore}
            selection={selection}
          />
        </div>
      )}

      {selecting && (
        <div className="fixed inset-x-0 bottom-[calc(4rem+env(safe-area-inset-bottom))] z-40 px-3 pb-2 md:bottom-4 md:left-60 md:px-8">
          <div className="mx-auto flex max-w-3xl items-center gap-2 rounded-xl border bg-card p-2 pl-4 shadow-lg">
            <p className="mr-auto text-sm">
              <span className="font-semibold">{selected.size}</span> selected
            </p>
            {selected.size < total && (
              <Button variant="ghost" size="sm" onClick={() => void selectAll()} disabled={selectingAll}>
                {selectingAll ? "Selecting…" : `All ${total}`}
              </Button>
            )}
            {selected.size > 0 && (
              <Button variant="ghost" size="sm" onClick={() => setSelected(new Set())}>
                Clear
              </Button>
            )}
            <Button variant="outline" size="sm" onClick={stopSelecting}>
              Done
            </Button>
            <Button size="sm" disabled={!selected.size || selected.size > 500} onClick={() => setBulkOpen(true)}>
              Edit
            </Button>
          </div>
        </div>
      )}
      <BulkEditDialog
        open={bulkOpen}
        pinIds={[...selected]}
        onClose={() => setBulkOpen(false)}
        onDone={(updated, summary) => {
          setBulkOpen(false);
          stopSelecting();
          setNotice(`Updated ${updated} ${updated === 1 ? "pin" : "pins"}: ${summary.join("; ")}.`);
        }}
      />

      <FilterDrawer open={drawerOpen} onClose={() => setDrawerOpen(false)} filters={filters} onApply={update} />
    </div>
  );
}
