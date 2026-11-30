/** Pin Details (requirements 7.3): photos, details, Edit / Move to display / Delete. */

import { ArrowLeft, ImageOff, LayoutPanelTop, MoreHorizontal, Pencil, Trash2 } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router";

import { errorMessage } from "@/api/http";
import { useDeletePin, useDisplays, usePin, useUpdatePin } from "@/api/queries";
import type { PinDetail } from "@/api/types";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { Button, buttonVariants } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Card, EmptyState, ErrorNote, PageSpinner, SectionLabel } from "@/components/ui/misc";
import { formatDate, placeLabel } from "@/lib/format";
import { cn } from "@/lib/utils";

export function useBack(fallback = "/pins") {
  const navigate = useNavigate();
  const location = useLocation();
  // location.key is "default" when this is the first page of the session (e.g. a shared link).
  return () => (location.key !== "default" ? navigate(-1) : navigate(fallback));
}

export function PinDetailPage() {
  const { id } = useParams();
  const pin = usePin(id);
  const back = useBack();

  if (pin.isPending) return <PageSpinner />;
  if (pin.isError || !pin.data) {
    return (
      <Card>
        <EmptyState title="Pin not found">
          <Link to="/pins" className="text-primary underline">
            Back to the collection
          </Link>
        </EmptyState>
      </Card>
    );
  }
  return <PinDetailView pin={pin.data} onBack={back} />;
}

function PinDetailView({ pin, onBack }: { pin: PinDetail; onBack: () => void }) {
  const navigate = useNavigate();
  const [photoIndex, setPhotoIndex] = useState(() => Math.max(0, pin.photos.findIndex((p) => p.is_primary)));
  const [menuOpen, setMenuOpen] = useState(false);
  const [moveOpen, setMoveOpen] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const del = useDeletePin();
  const photo = pin.photos[Math.min(photoIndex, pin.photos.length - 1)];

  return (
    <div className="space-y-4">
      {/* Top bar */}
      <div className="flex items-center justify-between gap-2">
        <Button variant="ghost" size="sm" onClick={onBack} className="-ml-2">
          <ArrowLeft /> Back
        </Button>
        <div className="relative flex items-center gap-1">
          <Link to={`/pins/${pin.id}/edit`} className={buttonVariants({ variant: "outline", size: "sm" })}>
            <Pencil /> Edit
          </Link>
          <Button variant="ghost" size="icon" aria-label="More actions" onClick={() => setMenuOpen((o) => !o)}>
            <MoreHorizontal />
          </Button>
          {menuOpen && (
            <div className="absolute right-0 top-11 z-30 w-44 rounded-md border bg-card py-1 shadow-lg" onMouseLeave={() => setMenuOpen(false)}>
              <button
                type="button"
                className="flex w-full items-center gap-2 px-3 py-2 text-sm text-destructive hover:bg-muted"
                onClick={() => {
                  setMenuOpen(false);
                  setDeleteOpen(true);
                }}
              >
                <Trash2 className="size-4" /> Delete pin
              </button>
            </div>
          )}
        </div>
      </div>

      <div className="grid gap-4 md:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
        {/* Photos */}
        <div className="space-y-2">
          <div className="flex aspect-square items-center justify-center overflow-hidden rounded-lg border bg-muted">
            {photo ? (
              <img src={photo.medium_url} alt={pin.name} className="size-full object-contain" />
            ) : (
              <EmptyState icon={<ImageOff />} title="No photo yet">
                <Link to={`/pins/${pin.id}/edit`} className="text-primary underline">
                  Add one
                </Link>
              </EmptyState>
            )}
          </div>
          {pin.photos.length > 1 && (
            <div className="flex gap-2 overflow-x-auto">
              {pin.photos.map((p, i) => (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => setPhotoIndex(i)}
                  className={cn(
                    "size-16 shrink-0 overflow-hidden rounded-md border-2 bg-muted",
                    i === photoIndex ? "border-primary" : "border-transparent",
                  )}
                >
                  <img src={p.thumb_url} alt="" className="size-full object-contain" />
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Details */}
        <Card className="space-y-4 p-4">
          <div>
            <h1 className="text-2xl font-bold tracking-tight">{pin.name}</h1>
            <p className={cn("text-sm", pin.artist ? "text-muted-foreground" : "italic text-muted-foreground/70")}>
              {pin.artist ? `by ${pin.artist.name}` : "Artist not assigned"}
            </p>
            <div className="mt-2 flex flex-wrap gap-1.5">
              {pin.category && (
                <Link to={`/pins?category_id=${pin.category.id}`} className="rounded-full bg-primary-soft px-2.5 py-0.5 text-xs font-medium text-primary">
                  {pin.category.name}
                </Link>
              )}
              {pin.themes.map((t) => (
                <Link key={t.id} to={`/pins?theme_id=${t.id}`} className="rounded-full bg-muted px-2.5 py-0.5 text-xs text-muted-foreground">
                  {t.name}
                </Link>
              ))}
            </div>
          </div>

          {pin.description && <p className="text-sm">{pin.description}</p>}

          <div className="space-y-2 border-t pt-3">
            <SectionLabel>Acquisition</SectionLabel>
            <dl className="grid grid-cols-[8rem_1fr] gap-y-2 text-sm">
              <Row label="Acquired">{formatDate(pin.acquisition_date)}</Row>
              <Row label="Location">
                {placeLabel(pin.acquisition_location) ||
                  (pin.event?.location ? <span className="text-muted-foreground">{placeLabel(pin.event.location)} (event)</span> : "")}
              </Row>
              <Row label="Event">{pin.event?.name}</Row>
            </dl>
          </div>

          <div className="flex items-center justify-between gap-2 border-t pt-3">
            <div className="text-sm">
              <SectionLabel>Display</SectionLabel>
              <p className="mt-1">
                {pin.display_location ? (
                  [pin.display_location.room, pin.display_location.name].filter(Boolean).join(" · ")
                ) : (
                  <span className="text-muted-foreground">Unassigned</span>
                )}
              </p>
            </div>
            <Button variant="outline" size="sm" onClick={() => setMoveOpen(true)}>
              <LayoutPanelTop /> Move to display
            </Button>
          </div>

          {pin.personal_notes && (
            <div className="space-y-1 border-t pt-3">
              <SectionLabel>Personal notes</SectionLabel>
              <p className="whitespace-pre-line text-sm">{pin.personal_notes}</p>
            </div>
          )}
        </Card>
      </div>

      <MoveDialog pin={pin} open={moveOpen} onClose={() => setMoveOpen(false)} />
      <ConfirmDialog
        open={deleteOpen}
        onClose={() => setDeleteOpen(false)}
        title="Delete this pin?"
        pending={del.isPending}
        error={del.isError ? errorMessage(del.error) : null}
        onConfirm={() => del.mutate(pin.id, { onSuccess: () => navigate("/pins", { replace: true }) })}
      >
        <p>
          <strong>{pin.name}</strong> and its {pin.photos.length === 1 ? "photo" : `${pin.photos.length} photos`} will be
          permanently deleted.
        </p>
      </ConfirmDialog>
    </div>
  );
}

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <>
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="font-medium">{children || <span className="font-normal text-muted-foreground">—</span>}</dd>
    </>
  );
}

function MoveDialog({ pin, open, onClose }: { pin: PinDetail; open: boolean; onClose: () => void }) {
  const displays = useDisplays();
  const update = useUpdatePin(pin.id);
  const current = pin.display_location?.id ?? null;

  const move = (displayId: string | null) =>
    update.mutate({ display_location_id: displayId }, { onSuccess: onClose });

  return (
    <Dialog open={open} onClose={onClose} title="Move to display" variant="sheet">
      <div className="space-y-2">
        {displays.isPending && <PageSpinner />}
        {displays.data?.items.length === 0 && (
          <p className="text-sm text-muted-foreground">No displays yet. You can add banners and boards on the Displays screen.</p>
        )}
        {[...(displays.data?.items ?? []).map((d) => ({ id: d.id as string | null, label: d.name, sub: [d.type, d.room].filter(Boolean).join(" · ") })), { id: null, label: "Unassigned", sub: "Not on a display" }].map(
          (opt) => (
            <button
              key={opt.id ?? "none"}
              type="button"
              disabled={update.isPending}
              onClick={() => move(opt.id)}
              className={cn(
                "flex w-full items-center justify-between rounded-md border px-3 py-2.5 text-left hover:bg-muted",
                opt.id === current && "border-primary bg-primary-soft",
              )}
            >
              <span>
                <span className="block text-sm font-medium">{opt.label}</span>
                <span className="block text-xs text-muted-foreground">{opt.sub}</span>
              </span>
              {opt.id === current && <span className="text-xs font-medium text-primary">Current</span>}
            </button>
          ),
        )}
        {update.isError && <ErrorNote>{errorMessage(update.error)}</ErrorNote>}
      </div>
    </Dialog>
  );
}
