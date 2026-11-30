/**
 * Photos (requirements 9): resized in the browser, uploaded one at a time so the
 * chosen order is kept, with progress for each file.
 *
 *  - usePendingPhotos / PendingPhotos: the Add form, where the pin doesn't exist yet.
 *  - PinPhotoManager: an existing pin (Edit), changes apply immediately.
 */

import { AlertCircle, Camera, ChevronLeft, ChevronRight, Star, Trash2 } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";

import { errorMessage } from "@/api/http";
import { uploadPhoto, usePhotoActions } from "@/api/queries";
import type { PinDetail } from "@/api/types";
import { ErrorNote, Spinner } from "@/components/ui/misc";
import { resizeImage } from "@/lib/image-resize";
import { cn, newId } from "@/lib/utils";

const ACCEPT = "image/*";

function AddTile({ onFiles, busy }: { onFiles: (files: File[]) => void; busy?: boolean }) {
  const input = useRef<HTMLInputElement>(null);
  return (
    <>
      <button
        type="button"
        onClick={() => input.current?.click()}
        disabled={busy}
        className="flex aspect-square flex-col items-center justify-center gap-1 rounded-md border-2 border-dashed text-muted-foreground hover:bg-muted"
      >
        {busy ? <Spinner /> : <Camera className="size-6" />}
        <span className="text-xs font-medium">Add photos</span>
      </button>
      {/* image/* lets phones offer the camera or the photo library. */}
      <input
        ref={input}
        type="file"
        accept={ACCEPT}
        multiple
        hidden
        onChange={(e) => {
          const files = Array.from(e.target.files ?? []);
          e.target.value = "";
          if (files.length) onFiles(files);
        }}
      />
    </>
  );
}

function TileControls({
  isPrimary,
  onPrimary,
  onLeft,
  onRight,
  onRemove,
  disabled,
}: {
  isPrimary: boolean;
  onPrimary: () => void;
  onLeft?: () => void;
  onRight?: () => void;
  onRemove: () => void;
  disabled?: boolean;
}) {
  const btn = "rounded bg-black/55 p-1 text-white hover:bg-black/75 disabled:opacity-40";
  return (
    <>
      <button
        type="button"
        onClick={onPrimary}
        disabled={disabled || isPrimary}
        aria-label={isPrimary ? "Primary photo" : "Make primary"}
        className={cn("absolute left-1 top-1 rounded-full p-1", isPrimary ? "bg-primary text-primary-foreground" : "bg-black/55 text-white")}
      >
        <Star className={cn("size-3.5", isPrimary && "fill-current")} />
      </button>
      <button type="button" onClick={onRemove} disabled={disabled} aria-label="Remove photo" className={cn(btn, "absolute right-1 top-1")}>
        <Trash2 className="size-3.5" />
      </button>
      <div className="absolute inset-x-1 bottom-1 flex justify-between">
        <button type="button" onClick={onLeft} disabled={disabled || !onLeft} aria-label="Move earlier" className={btn}>
          <ChevronLeft className="size-3.5" />
        </button>
        <button type="button" onClick={onRight} disabled={disabled || !onRight} aria-label="Move later" className={btn}>
          <ChevronRight className="size-3.5" />
        </button>
      </div>
    </>
  );
}

// ---------- pending photos (Add form) ----------

export interface PendingPhoto {
  key: string;
  file: File;
  preview: string;
  status: "ready" | "uploading" | "done" | "error";
  progress: number;
  error?: string;
}

function move<T>(list: T[], from: number, to: number): T[] {
  const next = [...list];
  const [item] = next.splice(from, 1);
  next.splice(to, 0, item);
  return next;
}

export function usePendingPhotos() {
  const [items, setItems] = useState<PendingPhoto[]>([]);
  const [primaryKey, setPrimaryKey] = useState<string | null>(null);
  const [preparing, setPreparing] = useState(false);
  const itemsRef = useRef(items);
  itemsRef.current = items;

  useEffect(() => () => itemsRef.current.forEach((i) => URL.revokeObjectURL(i.preview)), []);

  const add = useCallback(async (files: File[]) => {
    setPreparing(true);
    try {
      const resized = await Promise.all(files.map((f) => resizeImage(f)));
      const next = resized.map((file) => ({
        key: newId(),
        file,
        preview: URL.createObjectURL(file),
        status: "ready" as const,
        progress: 0,
      }));
      setItems((cur) => [...cur, ...next]);
      setPrimaryKey((k) => k ?? next[0]?.key ?? null);
    } finally {
      setPreparing(false);
    }
  }, []);

  const remove = (key: string) => {
    setItems((cur) => {
      const gone = cur.find((i) => i.key === key);
      if (gone) URL.revokeObjectURL(gone.preview);
      const next = cur.filter((i) => i.key !== key);
      setPrimaryKey((k) => (k === key ? (next[0]?.key ?? null) : k));
      return next;
    });
  };

  const reorder = (from: number, to: number) => setItems((cur) => move(cur, from, to));

  const patch = (key: string, p: Partial<PendingPhoto>) =>
    setItems((cur) => cur.map((i) => (i.key === key ? { ...i, ...p } : i)));

  /** Uploads every photo not yet uploaded. Resolves to the number that failed. */
  const uploadAll = async (pinId: string): Promise<number> => {
    let failed = 0;
    for (const item of itemsRef.current) {
      if (item.status === "done") continue;
      patch(item.key, { status: "uploading", progress: 0, error: undefined });
      try {
        await uploadPhoto(pinId, item.file, (p) => patch(item.key, { progress: p }), item.key === primaryKey);
        patch(item.key, { status: "done", progress: 1 });
      } catch (e) {
        failed += 1;
        patch(item.key, { status: "error", error: errorMessage(e) });
      }
    }
    return failed;
  };

  const reset = () => {
    itemsRef.current.forEach((i) => URL.revokeObjectURL(i.preview));
    setItems([]);
    setPrimaryKey(null);
  };

  return { items, primaryKey, setPrimaryKey, preparing, add, remove, reorder, uploadAll, reset };
}

export function PendingPhotos({ state, disabled }: { state: ReturnType<typeof usePendingPhotos>; disabled?: boolean }) {
  const { items, primaryKey, setPrimaryKey, preparing, add, remove, reorder } = state;
  return (
    <div className="grid grid-cols-3 gap-2 sm:grid-cols-5">
      {items.map((item, i) => (
        <div key={item.key} className="relative aspect-square overflow-hidden rounded-md border bg-muted">
          <img src={item.preview} alt="" className="size-full object-contain" />
          {item.status === "uploading" && (
            <div className="absolute inset-x-0 bottom-0 h-1.5 bg-black/20">
              <div className="h-full bg-primary transition-[width]" style={{ width: `${Math.round(item.progress * 100)}%` }} />
            </div>
          )}
          {item.status === "error" && (
            <div className="absolute inset-0 flex items-center justify-center bg-destructive/70 p-1 text-center text-[11px] text-white" title={item.error}>
              <AlertCircle className="mr-1 size-4 shrink-0" /> Failed
            </div>
          )}
          {item.status === "ready" && (
            <TileControls
              isPrimary={item.key === primaryKey}
              onPrimary={() => setPrimaryKey(item.key)}
              onLeft={i > 0 ? () => reorder(i, i - 1) : undefined}
              onRight={i < items.length - 1 ? () => reorder(i, i + 1) : undefined}
              onRemove={() => remove(item.key)}
              disabled={disabled}
            />
          )}
        </div>
      ))}
      <AddTile onFiles={(f) => void add(f)} busy={preparing} />
    </div>
  );
}

// ---------- existing pin (Edit) ----------

export function PinPhotoManager({ pin }: { pin: PinDetail }) {
  const actions = usePhotoActions(pin.id);
  const [uploads, setUploads] = useState<{ key: string; name: string; progress: number }[]>([]);
  const [error, setError] = useState<string | null>(null);
  const busy = actions.setPrimary.isPending || actions.reorder.isPending || actions.remove.isPending;

  const addFiles = async (files: File[]) => {
    setError(null);
    for (const original of files) {
      const key = newId();
      setUploads((u) => [...u, { key, name: original.name, progress: 0 }]);
      try {
        const file = await resizeImage(original);
        await uploadPhoto(pin.id, file, (p) => setUploads((u) => u.map((x) => (x.key === key ? { ...x, progress: p } : x))));
        await actions.refresh();
      } catch (e) {
        setError(`${original.name}: ${errorMessage(e)}`);
      } finally {
        setUploads((u) => u.filter((x) => x.key !== key));
      }
    }
  };

  const ids = pin.photos.map((p) => p.id);
  const reorderTo = (from: number, to: number) => actions.reorder.mutate(move(ids, from, to));
  const anyError = error ?? (actions.reorder.error || actions.remove.error || actions.setPrimary.error ? errorMessage(actions.reorder.error ?? actions.remove.error ?? actions.setPrimary.error) : null);

  return (
    <div className="space-y-2">
      <div className="grid grid-cols-3 gap-2 sm:grid-cols-5">
        {pin.photos.map((p, i) => (
          <div key={p.id} className="relative aspect-square overflow-hidden rounded-md border bg-muted">
            <img src={p.thumb_url} alt="" className="size-full object-contain" />
            <TileControls
              isPrimary={p.is_primary}
              onPrimary={() => actions.setPrimary.mutate(p.id)}
              onLeft={i > 0 ? () => reorderTo(i, i - 1) : undefined}
              onRight={i < pin.photos.length - 1 ? () => reorderTo(i, i + 1) : undefined}
              onRemove={() => {
                if (window.confirm("Delete this photo?")) actions.remove.mutate(p.id);
              }}
              disabled={busy}
            />
          </div>
        ))}
        {uploads.map((u) => (
          <div key={u.key} className="relative flex aspect-square items-center justify-center rounded-md border bg-muted">
            <Spinner />
            <div className="absolute inset-x-0 bottom-0 h-1.5 bg-black/20">
              <div className="h-full bg-primary" style={{ width: `${Math.round(u.progress * 100)}%` }} />
            </div>
          </div>
        ))}
        <AddTile onFiles={(f) => void addFiles(f)} />
      </div>
      {anyError && <ErrorNote>{anyError}</ErrorNote>}
    </div>
  );
}
