/** Bulk edit for a gallery selection (requirements 7.7, 12.5): set or clear artist,
 * category, event and location; add or remove themes. One request, all-or-nothing. */

import { useState } from "react";

import { errorMessage } from "@/api/http";
import { useBulkUpdate, type Option } from "@/api/queries";
import type { BulkChanges, UUID } from "@/api/types";
import { EntityPicker } from "@/components/entity-picker";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Label } from "@/components/ui/input";
import { ErrorNote } from "@/components/ui/misc";
import { cn } from "@/lib/utils";

type Mode = "keep" | "set" | "clear";

const FIELDS = [
  { key: "artist_id", resource: "artists", label: "Artist", clearLabel: "No artist" },
  { key: "category_id", resource: "categories", label: "Category", clearLabel: "No category" },
  { key: "event_id", resource: "events", label: "Event", clearLabel: "No event" },
  { key: "acquisition_location_id", resource: "locations", label: "Acquisition location", clearLabel: "No location" },
] as const;

type FieldKey = (typeof FIELDS)[number]["key"];

interface FieldState {
  mode: Mode;
  value: Option | null;
}

const initial = (): Record<FieldKey, FieldState> => ({
  artist_id: { mode: "keep", value: null },
  category_id: { mode: "keep", value: null },
  event_id: { mode: "keep", value: null },
  acquisition_location_id: { mode: "keep", value: null },
});

/** Turns the form into the API's changes object plus a human summary; null if nothing to do. */
export function buildChanges(
  fields: Record<FieldKey, FieldState>,
  add: Option[],
  remove: Option[],
): { changes: BulkChanges; summary: string[] } | null {
  const changes: BulkChanges = {};
  const summary: string[] = [];
  for (const f of FIELDS) {
    const s = fields[f.key];
    if (s.mode === "set" && s.value) {
      changes[f.key] = s.value.id;
      summary.push(`${f.label}: ${s.value.label}`);
    } else if (s.mode === "clear") {
      changes[f.key] = null;
      summary.push(f.clearLabel);
    }
  }
  const removeIds = new Set(remove.map((o) => o.id));
  const adding = add.filter((o) => !removeIds.has(o.id));
  if (adding.length) {
    changes.add_theme_ids = adding.map((o) => o.id);
    summary.push(`Add ${adding.map((o) => o.label).join(", ")}`);
  }
  if (remove.length) {
    changes.remove_theme_ids = remove.map((o) => o.id);
    summary.push(`Remove ${remove.map((o) => o.label).join(", ")}`);
  }
  return summary.length ? { changes, summary } : null;
}

export function BulkEditDialog({
  open, pinIds, onClose, onDone,
}: {
  open: boolean;
  pinIds: UUID[];
  onClose: () => void;
  onDone: (updated: number, summary: string[]) => void;
}) {
  const bulk = useBulkUpdate();
  const [fields, setFields] = useState(initial);
  const [add, setAdd] = useState<Option[]>([]);
  const [remove, setRemove] = useState<Option[]>([]);
  const plan = buildChanges(fields, add, remove);
  const n = pinIds.length;

  const reset = () => {
    setFields(initial());
    setAdd([]);
    setRemove([]);
    bulk.reset();
  };
  const close = () => {
    if (bulk.isPending) return;
    reset();
    onClose();
  };
  const apply = () => {
    if (!plan) return;
    bulk.mutate(
      { pinIds, changes: plan.changes },
      {
        onSuccess: (r) => {
          reset();
          onDone(r.updated, plan.summary);
        },
      },
    );
  };
  const setField = (key: FieldKey, patch: Partial<FieldState>) => setFields((f) => ({ ...f, [key]: { ...f[key], ...patch } }));

  return (
    <Dialog
      open={open}
      onClose={close}
      variant="sheet"
      title={`Edit ${n} ${n === 1 ? "pin" : "pins"}`}
      footer={
        <>
          <Button variant="ghost" onClick={close} disabled={bulk.isPending}>
            Cancel
          </Button>
          <Button onClick={apply} disabled={!plan || bulk.isPending}>
            {bulk.isPending ? "Saving…" : `Apply to ${n}`}
          </Button>
        </>
      }
    >
      <div className="space-y-5">
        <p className="text-sm text-muted-foreground">Only what you change here is changed. Everything else on these pins stays as it is.</p>

        {FIELDS.map((f) => {
          const s = fields[f.key];
          return (
            <section key={f.key} className="space-y-2">
              <div className="flex items-center justify-between gap-2">
                <Label htmlFor={`bulk-${f.key}`}>{f.label}</Label>
                <ModeSwitch value={s.mode} onChange={(mode) => setField(f.key, { mode })} />
              </div>
              {s.mode === "set" && (
                <EntityPicker
                  id={`bulk-${f.key}`}
                  resource={f.resource}
                  value={s.value}
                  onChange={(value) => setField(f.key, { value })}
                  placeholder={`Search or add ${f.label.toLowerCase()}…`}
                />
              )}
              {s.mode === "clear" && <p className="text-xs text-muted-foreground">Removes the {f.label.toLowerCase()} from all {n}.</p>}
            </section>
          );
        })}

        <section className="space-y-2">
          <Label htmlFor="bulk-add-themes">Add themes</Label>
          <EntityPicker id="bulk-add-themes" resource="themes" multiple value={add} onChange={setAdd} placeholder="Search or add themes…" />
        </section>
        <section className="space-y-2">
          <Label htmlFor="bulk-remove-themes">Remove themes</Label>
          <EntityPicker
            id="bulk-remove-themes"
            resource="themes"
            multiple
            allowCreate={false}
            value={remove}
            onChange={setRemove}
            placeholder="Search themes…"
          />
        </section>

        {plan && (
          <div className="rounded-lg bg-muted p-3 text-sm">
            <p className="font-medium">For all {n}:</p>
            <ul className="mt-1 list-disc pl-5 text-muted-foreground">
              {plan.summary.map((line) => (
                <li key={line}>{line}</li>
              ))}
            </ul>
          </div>
        )}
        {bulk.isError && <ErrorNote>{errorMessage(bulk.error)}</ErrorNote>}
      </div>
    </Dialog>
  );
}

function ModeSwitch({ value, onChange }: { value: Mode; onChange: (m: Mode) => void }) {
  return (
    <div className="inline-flex rounded-md border bg-muted p-0.5 text-xs">
      {(
        [
          ["keep", "Keep"],
          ["set", "Set"],
          ["clear", "Clear"],
        ] as const
      ).map(([m, label]) => (
        <button
          key={m}
          type="button"
          aria-pressed={value === m}
          onClick={() => onChange(m)}
          className={cn("rounded px-2.5 py-1", value === m ? "bg-card font-medium shadow-sm" : "text-muted-foreground")}
        >
          {label}
        </button>
      ))}
    </div>
  );
}
