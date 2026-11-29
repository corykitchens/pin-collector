import { X } from "lucide-react";
import { useState } from "react";

import { useCategories, useDisplays, useLookupOne, useLookupOptions, type Option } from "@/api/queries";
import type { LookupResource, PinFilters } from "@/api/types";
import { EntityPicker } from "@/components/entity-picker";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Label } from "@/components/ui/input";
import { cn } from "@/lib/utils";

import { clearFilters, FLAG_KEYS, FLAG_LABELS, type ListKey, toggleListValue } from "./filters";

const RESOURCE_FOR: Record<ListKey, LookupResource> = {
  category_id: "categories",
  theme_id: "themes",
  artist_id: "artists",
  location_id: "locations",
  event_id: "events",
  display_id: "displays",
};

/** Chip for one active filter value; resolves the name from the id in the URL. */
function ValueChip({ listKey, id, onRemove }: { listKey: ListKey; id: string; onRemove: () => void }) {
  const one = useLookupOne(RESOURCE_FOR[listKey], id);
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-primary-soft py-1 pl-3 pr-1.5 text-xs font-medium text-primary">
      {one.data?.label ?? "…"}
      <button type="button" onClick={onRemove} aria-label="Remove filter" className="rounded-full p-0.5 hover:bg-primary/10">
        <X className="size-3.5" />
      </button>
    </span>
  );
}

export function ActiveFilterChips({ filters, onChange }: { filters: PinFilters; onChange: (f: PinFilters) => void }) {
  const lists = (Object.keys(RESOURCE_FOR) as ListKey[]).flatMap((key) => (filters[key] ?? []).map((id) => ({ key, id })));
  const flags = FLAG_KEYS.filter((k) => filters[k]);
  if (!lists.length && !flags.length) return null;
  return (
    <div className="flex flex-wrap items-center gap-1.5">
      {lists.map(({ key, id }) => (
        <ValueChip key={`${key}:${id}`} listKey={key} id={id} onRemove={() => onChange(toggleListValue(filters, key, id))} />
      ))}
      {flags.map((k) => (
        <span key={k} className="inline-flex items-center gap-1 rounded-full bg-primary-soft py-1 pl-3 pr-1.5 text-xs font-medium text-primary">
          {FLAG_LABELS[k]}
          <button type="button" aria-label="Remove filter" onClick={() => onChange({ ...filters, [k]: undefined })}>
            <X className="size-3.5" />
          </button>
        </span>
      ))}
      <button type="button" className="px-2 text-xs text-muted-foreground underline" onClick={() => onChange(clearFilters(filters))}>
        Clear all
      </button>
    </div>
  );
}

/** Quick category chips under the search bar. */
export function CategoryChips({ filters, onChange }: { filters: PinFilters; onChange: (f: PinFilters) => void }) {
  const categories = useCategories();
  if (!categories.data?.length) return null;
  const selected = new Set(filters.category_id ?? []);
  return (
    <div className="-mx-4 flex gap-1.5 overflow-x-auto px-4 pb-1 [scrollbar-width:none]">
      {categories.data.map((c) => (
        <button
          key={c.id}
          type="button"
          onClick={() => onChange(toggleListValue(filters, "category_id", c.id))}
          className={cn(
            "shrink-0 rounded-full border px-3 py-1.5 text-xs font-medium",
            selected.has(c.id) ? "border-primary bg-primary text-primary-foreground" : "bg-card hover:bg-muted",
          )}
        >
          {c.name}
        </button>
      ))}
    </div>
  );
}

/** The drawer edits a draft; nothing changes until "Show pins". */
export function FilterDrawer({
  open,
  onClose,
  filters,
  onApply,
}: {
  open: boolean;
  onClose: () => void;
  filters: PinFilters;
  onApply: (f: PinFilters) => void;
}) {
  return (
    <Dialog open={open} onClose={onClose} title="Filters" variant="sheet">
      {open && <DrawerBody filters={filters} onApply={onApply} onClose={onClose} />}
    </Dialog>
  );
}

function DrawerBody({ filters, onApply, onClose }: { filters: PinFilters; onApply: (f: PinFilters) => void; onClose: () => void }) {
  const [draft, setDraft] = useState<PinFilters>(filters);
  // Picked options keep their labels locally; ids that came from the URL are looked up.
  const [picked, setPicked] = useState<Partial<Record<ListKey, Option[]>>>({});
  const displays = useDisplays();
  const categories = useCategories();
  const resolved: Partial<Record<ListKey, Option[]>> = {
    theme_id: useLookupOptions("themes", filters.theme_id ?? []),
    artist_id: useLookupOptions("artists", filters.artist_id ?? []),
    location_id: useLookupOptions("locations", filters.location_id ?? []),
    event_id: useLookupOptions("events", filters.event_id ?? []),
  };

  const pickerValue = (key: ListKey): Option[] =>
    (draft[key] ?? []).map(
      (id) => picked[key]?.find((o) => o.id === id) ?? resolved[key]?.find((o) => o.id === id) ?? { id, label: "…" },
    );

  const setList = (key: ListKey, options: Option[]) => {
    setPicked((p) => ({ ...p, [key]: options }));
    setDraft((d) => ({ ...d, [key]: options.length ? options.map((o) => o.id) : undefined }));
  };

  const pills = (key: ListKey, items: { id: string; name: string }[]) => (
    <div className="flex flex-wrap gap-1.5">
      {items.map((i) => {
        const on = draft[key]?.includes(i.id);
        return (
          <button
            key={i.id}
            type="button"
            onClick={() => setDraft((d) => toggleListValue(d, key, i.id))}
            className={cn(
              "rounded-full border px-3 py-1.5 text-xs font-medium",
              on ? "border-primary bg-primary text-primary-foreground" : "bg-card hover:bg-muted",
            )}
          >
            {i.name}
          </button>
        );
      })}
    </div>
  );

  return (
    <div className="space-y-5">
      {!!categories.data?.length && (
        <section className="space-y-2">
          <Label>Category</Label>
          {pills("category_id", categories.data)}
        </section>
      )}

      <section className="space-y-2">
        <div className="flex items-center justify-between">
          <Label htmlFor="f-themes">Themes</Label>
          {(draft.theme_id?.length ?? 0) > 1 && (
            <div className="inline-flex rounded-md border bg-muted p-0.5 text-xs">
              {(["any", "all"] as const).map((m) => (
                <button
                  key={m}
                  type="button"
                  onClick={() => setDraft((d) => ({ ...d, theme_match: m === "all" ? "all" : undefined }))}
                  className={cn("rounded px-2 py-1", (draft.theme_match ?? "any") === m ? "bg-card shadow-sm" : "text-muted-foreground")}
                >
                  {m === "any" ? "Any" : "All"}
                </button>
              ))}
            </div>
          )}
        </div>
        <EntityPicker id="f-themes" resource="themes" multiple allowCreate={false} value={pickerValue("theme_id")} onChange={(o) => setList("theme_id", o)} />
      </section>

      {(
        [
          ["artist_id", "artists", "Artist"],
          ["location_id", "locations", "Acquisition location"],
          ["event_id", "events", "Event"],
        ] as const
      ).map(([key, resource, label]) => (
        <section key={key} className="space-y-2">
          <Label htmlFor={`f-${key}`}>{label}</Label>
          <EntityPicker id={`f-${key}`} resource={resource} multiple allowCreate={false} value={pickerValue(key)} onChange={(o) => setList(key, o)} />
        </section>
      ))}

      {!!displays.data?.items.length && (
        <section className="space-y-2">
          <Label>Display</Label>
          {pills("display_id", displays.data.items)}
        </section>
      )}

      <section className="space-y-2">
        <Label>Tidy up</Label>
        <div className="flex flex-wrap gap-1.5">
          {FLAG_KEYS.map((k) => (
            <button
              key={k}
              type="button"
              onClick={() => setDraft((d) => ({ ...d, [k]: d[k] ? undefined : true }))}
              className={cn(
                "rounded-full border px-3 py-1.5 text-xs font-medium",
                draft[k] ? "border-primary bg-primary text-primary-foreground" : "bg-card hover:bg-muted",
              )}
            >
              {FLAG_LABELS[k]}
            </button>
          ))}
        </div>
      </section>

      <div className="safe-bottom sticky bottom-0 -mx-5 flex gap-2 border-t bg-card px-5 pt-3">
        <Button variant="ghost" onClick={() => setDraft(clearFilters(draft))}>
          Clear
        </Button>
        <Button
          className="flex-1"
          onClick={() => {
            onApply(draft);
            onClose();
          }}
        >
          Show pins
        </Button>
      </div>
    </div>
  );
}
