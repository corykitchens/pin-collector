/** Add a pin and Edit a pin. */

import { ArrowLeft } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { errorMessage } from "@/api/http";
import { useCreatePin, usePin, useUpdatePin } from "@/api/queries";
import type { PinDetail } from "@/api/types";
import { PendingPhotos, PinPhotoManager, usePendingPhotos } from "@/components/photo-uploader";
import { Button } from "@/components/ui/button";
import { Card, EmptyState, ErrorNote, PageSpinner, SectionLabel } from "@/components/ui/misc";
import { newId } from "@/lib/utils";

import { PageHeader } from "../misc/pages";
import { applyServerErrors, emptyValues, PinFields, toPayload, usePinForm, valuesFromPin, type PinFormValues } from "./pin-form";
import { useBack } from "./pin-detail-page";

/** Save bar: fixed above the bottom navigation on phones, inline on desktop. */
function SaveBar({ children }: { children: ReactNode }) {
  return (
    <div className="fixed inset-x-0 bottom-[calc(4rem+env(safe-area-inset-bottom))] z-20 border-t bg-card/95 px-4 py-3 backdrop-blur md:static md:mt-6 md:border-0 md:bg-transparent md:p-0">
      <div className="mx-auto flex max-w-6xl justify-end gap-2">{children}</div>
    </div>
  );
}

export function AddPinPage() {
  const navigate = useNavigate();
  const form = usePinForm(emptyValues);
  const photos = usePendingPhotos();
  const create = useCreatePin();
  const [pinId, setPinId] = useState(newId); // client id: a retried save never duplicates
  const [createdId, setCreatedId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [savedCount, setSavedCount] = useState(0);

  const save = (andAnother: boolean) =>
    form.handleSubmit(async (values) => {
      setError(null);
      setSaving(true);
      try {
        if (!createdId) {
          await create.mutateAsync({ ...toPayload(values), id: pinId });
          setCreatedId(pinId);
        }
        const failed = await photos.uploadAll(pinId);
        if (failed) {
          setError(`The pin was saved, but ${failed} photo${failed > 1 ? "s" : ""} failed to upload. Try again, or remove them.`);
          return;
        }
        if (andAnother) {
          // Keep the acquisition context: handy when entering a haul from one event or shop.
          const keep: PinFormValues = {
            ...emptyValues,
            event: values.event,
            location: values.location,
            acquisition_date: values.acquisition_date,
            display: values.display,
          };
          form.reset(keep);
          photos.reset();
          setCreatedId(null);
          setPinId(newId());
          setSavedCount((n) => n + 1);
          window.scrollTo({ top: 0 });
        } else {
          navigate(`/pins/${pinId}`, { replace: true });
        }
      } catch (e) {
        if (!applyServerErrors(form, e)) setError(errorMessage(e));
      } finally {
        setSaving(false);
      }
    })();

  return (
    <div className="pb-20 md:pb-0">
      <PageHeader
        title="Add a pin"
        subtitle={savedCount ? `${savedCount} saved this session` : "One record for each physical pin."}
      />
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void save(false);
        }}
        noValidate
      >
        <Card className="space-y-6 p-4 sm:p-6">
          <section className="space-y-2">
            <SectionLabel>Photos</SectionLabel>
            <PendingPhotos state={photos} disabled={saving} />
            <p className="text-xs text-muted-foreground">Optional. The star marks the main photo; photos can be added later too.</p>
          </section>
          <PinFields form={form} />
          {createdId && (
            <ErrorNote>
              Pin saved.{" "}
              <Link to={`/pins/${createdId}`} className="underline">
                Open it
              </Link>{" "}
              to add photos later instead.
            </ErrorNote>
          )}
          {error && <ErrorNote>{error}</ErrorNote>}
        </Card>
        <SaveBar>
          <Button variant="outline" disabled={saving} onClick={() => void save(true)}>
            Save &amp; add another
          </Button>
          <Button type="submit" disabled={saving}>
            {saving ? "Saving…" : "Save pin"}
          </Button>
        </SaveBar>
      </form>
    </div>
  );
}

export function EditPinPage() {
  const { id } = useParams();
  const pin = usePin(id);
  if (pin.isPending) return <PageSpinner />;
  if (!pin.data) {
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
  // Remount the form if a different pin is opened.
  return <EditForm key={pin.data.id} pin={pin.data} />;
}

function EditForm({ pin }: { pin: PinDetail }) {
  const navigate = useNavigate();
  const back = useBack(`/pins/${pin.id}`);
  const form = usePinForm(valuesFromPin(pin));
  const update = useUpdatePin(pin.id);
  const [error, setError] = useState<string | null>(null);

  const onSubmit = form.handleSubmit(async (values) => {
    setError(null);
    try {
      await update.mutateAsync(toPayload(values));
      navigate(`/pins/${pin.id}`, { replace: true });
    } catch (e) {
      if (!applyServerErrors(form, e)) setError(errorMessage(e));
    }
  });

  return (
    <div className="pb-20 md:pb-0">
      <div className="mb-2">
        <Button variant="ghost" size="sm" className="-ml-2" onClick={back}>
          <ArrowLeft /> Back
        </Button>
      </div>
      <PageHeader title="Edit pin" subtitle={pin.name} />
      <form onSubmit={onSubmit} noValidate>
        <Card className="space-y-6 p-4 sm:p-6">
          <section className="space-y-2">
            <SectionLabel>Photos</SectionLabel>
            <PinPhotoManager pin={pin} />
            <p className="text-xs text-muted-foreground">Photo changes save immediately.</p>
          </section>
          <PinFields form={form} excludeId={pin.id} />
          {error && <ErrorNote>{error}</ErrorNote>}
        </Card>
        <SaveBar>
          <Button variant="ghost" onClick={back} disabled={update.isPending}>
            Cancel
          </Button>
          <Button type="submit" disabled={update.isPending}>
            {update.isPending ? "Saving…" : "Save changes"}
          </Button>
        </SaveBar>
      </form>
    </div>
  );
}
