/** Building blocks shared by the management screens (requirements 7.7). */

import { ChevronRight, Merge, Plus, Search, Trash2, X } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { Link } from "react-router";

import { ApiError, errorMessage } from "@/api/http";
import { useDeleteLookup, useMergeLookup, useUsage, type ManagedResource, type Option } from "@/api/queries";
import type { UsageOut, UUID } from "@/api/types";
import { EntityPicker } from "@/components/entity-picker";
import { Button, buttonVariants } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { FieldError, Input, Label, Textarea } from "@/components/ui/input";
import { Card, EmptyState, ErrorNote, PageSpinner, Spinner } from "@/components/ui/misc";
import { PageHeader } from "@/features/misc/pages";
import { cn } from "@/lib/utils";

export function useDebounced<T>(value: T, ms = 200): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return v;
}

/** Gallery link showing the pins that use a record. */
export function pinsHref(key: "category_id" | "theme_id" | "artist_id" | "location_id" | "event_id", id: UUID) {
  return `/pins?${new URLSearchParams({ [key]: id })}`;
}

export function plural(n: number, one: string, many = `${one}s`) {
  return `${n} ${n === 1 ? one : many}`;
}

// ---------------------------------------------------------------- list screen

interface ShellProps {
  title: string;
  subtitle?: string;
  newLabel: string;
  onNew: () => void;
  search: string;
  onSearch: (q: string) => void;
  placeholder: string;
  sort: string;
  sortOptions: [string, string][];
  onSort: (s: string) => void;
  total?: number;
  loading: boolean;
  error: unknown;
  emptyTitle: string;
  emptyText: ReactNode;
  notice?: ReactNode;
  children: ReactNode;
}

export function ManageShell(p: ShellProps) {
  return (
    <>
      <PageHeader
        title={p.title}
        subtitle={p.subtitle}
        action={
          <Button size="sm" onClick={p.onNew}>
            <Plus /> {p.newLabel}
          </Button>
        }
      />
      {p.notice}
      <div className="mb-3 flex gap-2">
        <label className="relative flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
          <input
            type="search"
            value={p.search}
            onChange={(e) => p.onSearch(e.target.value)}
            placeholder={p.placeholder}
            className="h-10 w-full rounded-lg border border-input bg-card pl-9 pr-9 text-base outline-none focus-visible:ring-2 focus-visible:ring-ring sm:text-sm"
          />
          {p.search && (
            <button
              type="button"
              aria-label="Clear search"
              onClick={() => p.onSearch("")}
              className="absolute right-2 top-1/2 -translate-y-1/2 rounded p-1 text-muted-foreground hover:bg-muted"
            >
              <X className="size-4" />
            </button>
          )}
        </label>
        <select
          value={p.sort}
          onChange={(e) => p.onSort(e.target.value)}
          aria-label="Sort"
          className="h-10 rounded-lg border border-input bg-card px-2 text-sm"
        >
          {p.sortOptions.map(([v, label]) => (
            <option key={v} value={v}>
              {label}
            </option>
          ))}
        </select>
      </div>
      {p.loading ? (
        <PageSpinner />
      ) : p.error ? (
        <ErrorNote>{errorMessage(p.error)}</ErrorNote>
      ) : p.total === 0 ? (
        <Card>
          <EmptyState title={p.search ? "No matches" : p.emptyTitle}>{p.search ? "Try a different search." : p.emptyText}</EmptyState>
        </Card>
      ) : (
        <>
          {p.total !== undefined && <p className="mb-2 text-xs text-muted-foreground">{plural(p.total, "result")}</p>}
          <Card className="divide-y overflow-hidden">{p.children}</Card>
        </>
      )}
    </>
  );
}

interface RowProps {
  title: string;
  meta?: ReactNode;
  count?: number;
  leading?: ReactNode;
  onClick?: () => void;
  to?: string;
}

export function ListRow({ title, meta, count, leading, onClick, to }: RowProps) {
  const body = (
    <>
      {leading}
      <div className="min-w-0 flex-1">
        <p className="truncate font-medium">{title}</p>
        {meta && <p className="truncate text-xs text-muted-foreground">{meta}</p>}
      </div>
      {count !== undefined && (
        <span className={cn("shrink-0 text-sm tabular-nums", count ? "text-foreground" : "text-muted-foreground")}>
          {plural(count, "pin")}
        </span>
      )}
      <ChevronRight className="size-4 shrink-0 text-muted-foreground" />
    </>
  );
  const cls = "flex w-full items-center gap-3 px-4 py-3 text-left hover:bg-muted";
  return to ? (
    <Link to={to} className={cls}>
      {body}
    </Link>
  ) : (
    <button type="button" onClick={onClick} className={cls}>
      {body}
    </button>
  );
}

// ---------------------------------------------------------------- forms

export function Field({
  id, label, value, onChange, error, hint, type = "text", list, multiline, autoFocus,
}: {
  id: string;
  label: string;
  value: string;
  onChange: (v: string) => void;
  error?: string;
  hint?: string;
  type?: string;
  list?: string;
  multiline?: boolean;
  autoFocus?: boolean;
}) {
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>{label}</Label>
      {multiline ? (
        <Textarea id={id} value={value} onChange={(e) => onChange(e.target.value)} rows={3} />
      ) : (
        <Input id={id} type={type} value={value} list={list} autoFocus={autoFocus} onChange={(e) => onChange(e.target.value)} />
      )}
      {hint && !error && <p className="text-xs text-muted-foreground">{hint}</p>}
      <FieldError message={error} />
    </div>
  );
}

/** "" -> null, trimmed; for optional text fields sent to the API. */
export function orNull(v: string): string | null {
  return v.trim() ? v.trim() : null;
}

/** Field errors + a top-level message from an API error (422 fields, 409 name_taken). */
export function formErrors(err: unknown): { fields: Record<string, string>; message: string | null } {
  if (err instanceof ApiError) {
    if (err.code === "name_taken") return { fields: { name: err.body.detail }, message: null };
    if (Object.keys(err.body.fields).length) return { fields: err.body.fields, message: null };
  }
  return { fields: {}, message: err ? errorMessage(err) : null };
}

/** Dialog footer: destructive actions on the left, Cancel/Save on the right. */
export function FormFooter({
  onCancel, onSave, saving, saveLabel = "Save", left,
}: {
  onCancel: () => void;
  onSave: () => void;
  saving: boolean;
  saveLabel?: string;
  left?: ReactNode;
}) {
  return (
    <div className="flex w-full items-center gap-2">
      <div className="mr-auto flex gap-1">{left}</div>
      <Button variant="ghost" onClick={onCancel} disabled={saving}>
        Cancel
      </Button>
      <Button onClick={onSave} disabled={saving}>
        {saving ? "Saving…" : saveLabel}
      </Button>
    </div>
  );
}

export function IconAction({ label, onClick, children, danger }: { label: string; onClick: () => void; children: ReactNode; danger?: boolean }) {
  return (
    <Button variant="ghost" size="icon" aria-label={label} title={label} onClick={onClick} className={cn(danger && "text-destructive")}>
      {children}
    </Button>
  );
}

export function DeleteAction({ onClick }: { onClick: () => void }) {
  return (
    <IconAction label="Delete" onClick={onClick} danger>
      <Trash2 />
    </IconAction>
  );
}

export function MergeAction({ onClick }: { onClick: () => void }) {
  return (
    <IconAction label="Merge into another" onClick={onClick}>
      <Merge />
    </IconAction>
  );
}

export function ViewPinsLink({ href, count }: { href: string; count: number }) {
  if (!count) return <p className="text-xs text-muted-foreground">No pins yet.</p>;
  return (
    <Link to={href} className={cn(buttonVariants({ variant: "outline", size: "sm" }), "w-full")}>
      View {plural(count, "pin")}
    </Link>
  );
}

// ---------------------------------------------------------------- delete

const NOUN: Record<ManagedResource, string> = {
  categories: "category",
  themes: "theme",
  artists: "artist",
  locations: "location",
  events: "event",
};

function deleteEffect(resource: ManagedResource, u: UsageOut): string {
  const pins = plural(u.pins, "pin");
  switch (resource) {
    case "categories":
      return u.pins ? `${pins} will become uncategorised.` : "No pins use it.";
    case "themes":
      return u.pins ? `It will be removed from ${pins}.` : "No pins use it.";
    case "artists":
      return [
        u.pins ? `${pins} will have no artist.` : "No pins use it.",
        u.links ? `Its ${plural(u.links, "link")} will be deleted.` : "",
      ].join(" ");
    case "locations":
      return [
        u.pins ? `${pins} will lose their acquisition location.` : "No pins use it directly.",
        u.events ? `${plural(u.events, "event")} will lose their location${u.indirect_pins ? ` (affecting ${plural(u.indirect_pins, "more pin")})` : ""}.` : "",
      ].join(" ");
    case "events":
      return u.pins ? `${pins} will no longer be linked to it.` : "No pins use it.";
  }
}

export function DeleteDialog({
  resource, id, name, open, onClose, onDeleted,
}: {
  resource: ManagedResource;
  id: UUID;
  name: string;
  open: boolean;
  onClose: () => void;
  onDeleted: () => void;
}) {
  const usage = useUsage(resource, id, open);
  const del = useDeleteLookup(resource);
  const close = () => {
    del.reset();
    onClose();
  };
  return (
    <Dialog
      open={open}
      onClose={close}
      title={`Delete this ${NOUN[resource]}?`}
      footer={
        <>
          <Button variant="ghost" onClick={close} disabled={del.isPending}>
            Cancel
          </Button>
          <Button variant="destructive" disabled={del.isPending || !usage.data} onClick={() => del.mutate(id, { onSuccess: onDeleted })}>
            {del.isPending ? "Deleting…" : "Delete"}
          </Button>
        </>
      }
    >
      <div className="space-y-3 text-sm">
        <p>
          <strong>{name}</strong> will be deleted.
        </p>
        {usage.isLoading ? <Spinner /> : usage.data && <p>{deleteEffect(resource, usage.data)}</p>}
        <p className="text-muted-foreground">Pins themselves are never deleted.</p>
        {usage.isError && <ErrorNote>{errorMessage(usage.error)}</ErrorNote>}
        {del.isError && <ErrorNote>{errorMessage(del.error)}</ErrorNote>}
      </div>
    </Dialog>
  );
}

// ---------------------------------------------------------------- merge

export function MergeDialog({
  resource, id, name, pinCount, open, onClose, onMerged, extra,
}: {
  resource: "categories" | "themes" | "artists";
  id: UUID;
  name: string;
  pinCount: number;
  open: boolean;
  onClose: () => void;
  onMerged: (into: Option, moved: number) => void;
  extra?: string;
}) {
  const merge = useMergeLookup(resource);
  const [target, setTarget] = useState<Option | null>(null);
  const noun = NOUN[resource];
  const close = () => {
    setTarget(null);
    merge.reset();
    onClose();
  };
  return (
    <Dialog
      open={open}
      onClose={close}
      title={`Merge “${name}”`}
      footer={
        <>
          <Button variant="ghost" onClick={close} disabled={merge.isPending}>
            Cancel
          </Button>
          <Button
            disabled={!target || merge.isPending}
            onClick={() =>
              target &&
              merge.mutate(
                { id, intoId: target.id },
                {
                  onSuccess: (r) => {
                    setTarget(null);
                    onMerged(target, r.moved_pins);
                  },
                },
              )
            }
          >
            {merge.isPending ? "Merging…" : "Merge"}
          </Button>
        </>
      }
    >
      <div className="space-y-4 text-sm">
        <p>Use this for duplicates and typos. Pick the {noun} to keep:</p>
        <div className="space-y-1.5">
          <Label htmlFor="merge-target">Merge into</Label>
          <EntityPicker
            id="merge-target"
            resource={resource}
            value={target}
            onChange={setTarget}
            allowCreate={false}
            excludeIds={[id]}
            placeholder={`Search ${resource}…`}
          />
        </div>
        {target && (
          <div className="space-y-1 rounded-lg bg-muted p-3">
            <p>
              {pinCount ? `${plural(pinCount, "pin")} will move to` : "Nothing to move; merging just removes"}{" "}
              {pinCount ? <strong>{target.label}</strong> : <strong>{name}</strong>}
              {pinCount ? `, then “${name}” is deleted.` : "."}
            </p>
            <p className="text-xs text-muted-foreground">
              Empty fields on {target.label} are filled from {name}.{extra ? ` ${extra}` : ""}
            </p>
          </div>
        )}
        {merge.isError && <ErrorNote>{errorMessage(merge.error)}</ErrorNote>}
      </div>
    </Dialog>
  );
}

/** Brief confirmation line shown at the top of a list after an action. */
export function Notice({ text, onDismiss }: { text: string | null; onDismiss: () => void }) {
  useEffect(() => {
    if (!text) return;
    const t = setTimeout(onDismiss, 6000);
    return () => clearTimeout(t);
  }, [text, onDismiss]);
  if (!text) return null;
  return (
    <div role="status" className="mb-3 flex items-center justify-between gap-2 rounded-lg border bg-card px-3 py-2 text-sm">
      {text}
      <button type="button" onClick={onDismiss} aria-label="Dismiss" className="rounded p-1 text-muted-foreground hover:bg-muted">
        <X className="size-4" />
      </button>
    </div>
  );
}
