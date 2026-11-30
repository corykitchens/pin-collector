/**
 * Search-or-create field for artists, categories, themes, locations, events and
 * displays (requirements 7.4). Inline creation that hits `409 name_taken` quietly
 * selects the existing record.
 */

import { Check, ChevronsUpDown, Plus, X } from "lucide-react";
import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";

import { errorMessage } from "@/api/http";
import { useCreateLookup, useLookupSearch, type Option } from "@/api/queries";
import type { LookupResource } from "@/api/types";
import { Spinner } from "@/components/ui/misc";
import { cn } from "@/lib/utils";

interface BaseProps {
  resource: LookupResource;
  placeholder?: string;
  allowCreate?: boolean;
  id?: string;
  /** Records never offered (e.g. the record being merged). */
  excludeIds?: string[];
}

interface SingleProps extends BaseProps {
  multiple?: false;
  value: Option | null;
  onChange: (value: Option | null) => void;
}

interface MultiProps extends BaseProps {
  multiple: true;
  value: Option[];
  onChange: (value: Option[]) => void;
}

export function EntityPicker(props: SingleProps | MultiProps) {
  const { resource, placeholder = "Search…", allowCreate = true, excludeIds } = props;
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [debounced, setDebounced] = useState("");
  const [active, setActive] = useState(0);
  const listId = useId();
  const root = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const t = setTimeout(() => setDebounced(query), 200);
    return () => clearTimeout(t);
  }, [query]);

  useEffect(() => {
    if (!open) return;
    const close = (e: PointerEvent) => {
      if (root.current && !root.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", close);
    return () => document.removeEventListener("pointerdown", close);
  }, [open]);

  const results = useLookupSearch(resource, debounced, open);
  const create = useCreateLookup(resource);

  const selected: Option[] = props.multiple ? props.value : props.value ? [props.value] : [];
  const selectedIds = new Set(selected.map((o) => o.id));
  const options = (results.data ?? []).filter((o) => !excludeIds?.includes(o.id));
  const trimmed = query.trim();
  const exact = options.some((o) => o.label.toLowerCase() === trimmed.toLowerCase());
  const canCreate = allowCreate && trimmed.length > 0 && !exact;
  const rows: Array<{ kind: "option"; option: Option } | { kind: "create" }> = [
    ...options.map((option) => ({ kind: "option" as const, option })),
    ...(canCreate ? [{ kind: "create" as const }] : []),
  ];

  function choose(option: Option) {
    if (props.multiple) {
      props.onChange(selectedIds.has(option.id) ? props.value.filter((o) => o.id !== option.id) : [...props.value, option]);
      setQuery("");
      input.current?.focus();
    } else {
      props.onChange(option);
      setQuery("");
      setOpen(false);
    }
  }

  async function createAndChoose() {
    const option = await create.mutateAsync(trimmed);
    choose(option);
  }

  function onKeyDown(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setOpen(true);
      setActive((a) => Math.min(a + 1, rows.length - 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((a) => Math.max(a - 1, 0));
    } else if (e.key === "Enter" && open && rows[active]) {
      e.preventDefault();
      const row = rows[active];
      if (row.kind === "option") choose(row.option);
      else void createAndChoose();
    } else if (e.key === "Escape") {
      setOpen(false);
    } else if (e.key === "Backspace" && !query && props.multiple && props.value.length) {
      props.onChange(props.value.slice(0, -1));
    }
  }

  const showSingleValue = !props.multiple && props.value && !open;

  return (
    <div ref={root} className="relative">
      <div
        className={cn(
          "flex min-h-10 w-full flex-wrap items-center gap-1 rounded-md border border-input bg-card px-2 py-1",
          open && "ring-2 ring-ring",
        )}
        onClick={() => {
          setOpen(true);
          input.current?.focus();
        }}
      >
        {props.multiple &&
          props.value.map((o) => (
            <span key={o.id} className="inline-flex items-center gap-1 rounded-full bg-primary-soft px-2 py-0.5 text-xs text-primary">
              {o.label}
              <button
                type="button"
                aria-label={`Remove ${o.label}`}
                onClick={(e) => {
                  e.stopPropagation();
                  if (props.multiple) props.onChange(props.value.filter((v) => v.id !== o.id));
                }}
              >
                <X className="size-3" />
              </button>
            </span>
          ))}
        {showSingleValue ? (
          <span className="flex-1 truncate px-1 text-base sm:text-sm">{(props.value as Option).label}</span>
        ) : (
          <input
            ref={input}
            id={props.id}
            role="combobox"
            aria-expanded={open}
            aria-controls={listId}
            autoComplete="off"
            value={query}
            placeholder={selected.length && props.multiple ? "" : placeholder}
            onChange={(e) => {
              setQuery(e.target.value);
              setActive(0);
              setOpen(true);
            }}
            onFocus={() => setOpen(true)}
            onKeyDown={onKeyDown}
            className="h-8 min-w-24 flex-1 bg-transparent px-1 text-base outline-none placeholder:text-muted-foreground sm:text-sm"
          />
        )}
        {!props.multiple && props.value ? (
          <button
            type="button"
            aria-label="Clear"
            className="rounded p-1 text-muted-foreground hover:bg-muted"
            onClick={(e) => {
              e.stopPropagation();
              if (!props.multiple) props.onChange(null);
            }}
          >
            <X className="size-4" />
          </button>
        ) : (
          <ChevronsUpDown className="mr-1 size-4 text-muted-foreground" />
        )}
      </div>

      {open && (
        <ul
          id={listId}
          role="listbox"
          className="absolute z-40 mt-1 max-h-64 w-full overflow-y-auto rounded-md border bg-card py-1 shadow-lg"
        >
          {results.isPending && (
            <li className="flex justify-center py-3">
              <Spinner />
            </li>
          )}
          {!results.isPending && rows.length === 0 && (
            <li className="px-3 py-2 text-sm text-muted-foreground">{trimmed ? "No matches" : "Nothing here yet — type to add"}</li>
          )}
          {rows.map((row, i) =>
            row.kind === "option" ? (
              <li
                key={row.option.id}
                role="option"
                aria-selected={selectedIds.has(row.option.id)}
                onPointerDown={(e) => e.preventDefault()}
                onClick={() => choose(row.option)}
                onMouseEnter={() => setActive(i)}
                className={cn("flex cursor-pointer items-center justify-between px-3 py-2 text-sm", i === active && "bg-muted")}
              >
                <span className="truncate">{row.option.label}</span>
                {selectedIds.has(row.option.id) && <Check className="size-4 text-primary" />}
              </li>
            ) : (
              <li
                key="__create"
                role="option"
                aria-selected={false}
                onPointerDown={(e) => e.preventDefault()}
                onClick={() => void createAndChoose()}
                onMouseEnter={() => setActive(i)}
                className={cn("flex cursor-pointer items-center gap-2 px-3 py-2 text-sm text-primary", i === active && "bg-muted")}
              >
                {create.isPending ? <Spinner className="size-4" /> : <Plus className="size-4" />}
                Add “{trimmed}”
              </li>
            ),
          )}
          {create.isError && <li className="px-3 py-2 text-xs text-destructive">{errorMessage(create.error)}</li>}
        </ul>
      )}
    </div>
  );
}
