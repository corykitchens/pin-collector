/** Settings → Data: CSV export, backup, restore, storage usage, delete collection (requirements 7.8). */

import { Archive, Download, FileSpreadsheet, RotateCcw, Trash2 } from "lucide-react";
import { useState, type ReactNode } from "react";
import { useNavigate } from "react-router";

import { errorMessage } from "@/api/http";
import { useDeleteCollection, useRestore, useStorageUsage } from "@/api/queries";
import type { RestoreOut } from "@/api/types";
import { Button, buttonVariants } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Input, Label } from "@/components/ui/input";
import { Card, ErrorNote, SectionLabel } from "@/components/ui/misc";
import { formatBytes } from "@/lib/format";
import { cn } from "@/lib/utils";

export const CSV_URL = "/api/export/pins.csv";
export const BACKUP_URL = "/api/backup";

export function DataSection() {
  const usage = useStorageUsage();
  const [restoreOpen, setRestoreOpen] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const size = usage.data ? formatBytes(usage.data.total_bytes) : null;

  return (
    <Card className="space-y-4 p-4">
      <SectionLabel>Data</SectionLabel>

      <Row
        icon={<FileSpreadsheet />}
        title="Export to CSV"
        text="Every pin as a spreadsheet row. To export only some pins, filter the gallery and use its download button."
      >
        <a href={CSV_URL} download className={buttonVariants({ variant: "outline", size: "sm" })}>
          <Download /> CSV
        </a>
      </Row>

      <Row
        icon={<Archive />}
        title="Download a backup"
        text={`Everything, including every photo, in one .zip${size ? ` (about ${size})` : ""}. Keep it somewhere safe.`}
      >
        <a href={BACKUP_URL} download className={buttonVariants({ variant: "outline", size: "sm" })}>
          <Download /> Backup
        </a>
      </Row>

      <Row icon={<RotateCcw />} title="Restore from a backup" text="Replaces the whole collection with a backup's.">
        <Button variant="outline" size="sm" onClick={() => setRestoreOpen(true)}>
          Restore…
        </Button>
      </Row>

      <p className="text-xs text-muted-foreground">
        {usage.data
          ? `Storage: ${usage.data.pin_photo_count} photos, ${usage.data.object_count} files, ${size}.`
          : usage.isError
            ? "Storage usage unavailable."
            : "Measuring storage…"}
      </p>

      <div className="border-t pt-4">
        <Row icon={<Trash2 />} title="Delete collection" text="Removes every pin, photo and list. Your account stays.">
          <Button variant="outline" size="sm" className="text-destructive" onClick={() => setDeleteOpen(true)}>
            Delete…
          </Button>
        </Row>
      </div>

      <RestoreDialog open={restoreOpen} onClose={() => setRestoreOpen(false)} />
      <DeleteDialog open={deleteOpen} onClose={() => setDeleteOpen(false)} />
    </Card>
  );
}

function Row({ icon, title, text, children }: { icon: ReactNode; title: string; text: string; children: ReactNode }) {
  return (
    <div className="flex items-start gap-3">
      <span className="mt-0.5 text-muted-foreground [&_svg]:size-5">{icon}</span>
      <div className="min-w-0 flex-1">
        <p className="text-sm font-medium">{title}</p>
        <p className="text-xs text-muted-foreground">{text}</p>
      </div>
      <div className="shrink-0">{children}</div>
    </div>
  );
}

function TypeToConfirm({ word, value, onChange, disabled }: { word: string; value: string; onChange: (v: string) => void; disabled?: boolean }) {
  return (
    <div className="space-y-1.5">
      <Label htmlFor={`confirm-${word}`}>
        Type <span className="font-mono font-semibold">{word}</span> to confirm
      </Label>
      <Input
        id={`confirm-${word}`}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        autoComplete="off"
        autoCapitalize="characters"
        spellCheck={false}
        disabled={disabled}
      />
    </div>
  );
}

function RestoreDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const restore = useRestore();
  const [file, setFile] = useState<File | null>(null);
  const [typed, setTyped] = useState("");
  const [progress, setProgress] = useState(0);
  const [result, setResult] = useState<RestoreOut | null>(null);
  const busy = restore.isPending;

  const close = () => {
    if (busy) return; // the server is mid-restore; closing would only hide it
    setFile(null);
    setTyped("");
    setProgress(0);
    setResult(null);
    restore.reset();
    onClose();
  };

  const start = () => {
    if (!file) return;
    setProgress(0);
    restore.mutate({ file, onProgress: setProgress }, { onSuccess: setResult });
  };

  if (result) {
    return (
      <Dialog open={open} onClose={close} title="Collection restored" footer={<Button onClick={close}>Done</Button>}>
        <div className="space-y-2 text-sm">
          <p>
            Restored {result.counts.pins ?? 0} pins with {result.counts.pin_photos ?? 0} photos.
          </p>
          <p className="text-muted-foreground">
            {result.files_written} image files uploaded, {result.files_already_present} already in storage
            {result.files_removed ? `, ${result.files_removed} no longer needed and removed` : ""}.
          </p>
          {result.missing_media > 0 && (
            <ErrorNote>{result.missing_media} image file(s) were missing from the backup; those photos won't load.</ErrorNote>
          )}
        </div>
      </Dialog>
    );
  }

  return (
    <Dialog
      open={open}
      onClose={close}
      title="Restore from a backup"
      footer={
        <>
          <Button variant="ghost" onClick={close} disabled={busy}>
            Cancel
          </Button>
          <Button variant="destructive" onClick={start} disabled={busy || !file || typed !== "REPLACE"}>
            {busy ? "Restoring…" : "Replace collection"}
          </Button>
        </>
      }
    >
      <div className="space-y-4 text-sm">
        <p>
          Every pin, photo, category, theme, artist, place, event and display will be <strong>replaced</strong> by
          what's in the backup. Anything added since that backup is lost. Your account and sign-ins are kept.
        </p>
        <div className="flex items-center justify-between gap-3 rounded-lg bg-muted p-3">
          <p className="text-xs">Download a backup of the current collection first, just in case.</p>
          <a href={BACKUP_URL} download className={buttonVariants({ variant: "outline", size: "sm" })}>
            <Download /> Backup
          </a>
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="restore-file">Backup file (.zip)</Label>
          <input
            id="restore-file"
            type="file"
            accept=".zip,application/zip"
            disabled={busy}
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            className="block w-full text-sm file:mr-3 file:rounded-md file:border file:bg-card file:px-3 file:py-1.5 file:text-sm"
          />
          {file && <p className="text-xs text-muted-foreground">{formatBytes(file.size)}</p>}
        </div>
        <TypeToConfirm word="REPLACE" value={typed} onChange={setTyped} disabled={busy} />
        {busy && (
          <div className="space-y-1.5">
            <div className="h-2 overflow-hidden rounded-full bg-muted">
              <div className="h-full bg-primary transition-[width]" style={{ width: `${Math.round(progress * 100)}%` }} />
            </div>
            <p className="text-xs text-muted-foreground">
              {progress < 1
                ? `Uploading… ${Math.round(progress * 100)}%`
                : "Restoring on the server. This can take a few minutes; keep this page open."}
            </p>
          </div>
        )}
        {restore.isError && <ErrorNote>{errorMessage(restore.error)}</ErrorNote>}
      </div>
    </Dialog>
  );
}

function DeleteDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const del = useDeleteCollection();
  const navigate = useNavigate();
  const [typed, setTyped] = useState("");

  const close = () => {
    if (del.isPending) return;
    setTyped("");
    del.reset();
    onClose();
  };

  return (
    <Dialog
      open={open}
      onClose={close}
      title="Delete the whole collection?"
      footer={
        <>
          <Button variant="ghost" onClick={close} disabled={del.isPending}>
            Cancel
          </Button>
          <Button
            variant="destructive"
            disabled={del.isPending || typed !== "DELETE"}
            onClick={() =>
              del.mutate(undefined, {
                onSuccess: () => {
                  setTyped("");
                  onClose();
                  navigate("/", { replace: true });
                },
              })
            }
          >
            {del.isPending ? "Deleting…" : "Delete everything"}
          </Button>
        </>
      }
    >
      <div className="space-y-4 text-sm">
        <p>
          This permanently deletes every pin and photo, and every category, theme, artist, place, event and display.
          It can't be undone except by restoring a backup.
        </p>
        <div className="flex items-center justify-between gap-3 rounded-lg bg-muted p-3">
          <p className="text-xs">Download a backup first.</p>
          <a href={BACKUP_URL} download className={cn(buttonVariants({ variant: "outline", size: "sm" }))}>
            <Download /> Backup
          </a>
        </div>
        <TypeToConfirm word="DELETE" value={typed} onChange={setTyped} disabled={del.isPending} />
        {del.isError && <ErrorNote>{errorMessage(del.error)}</ErrorNote>}
      </div>
    </Dialog>
  );
}
