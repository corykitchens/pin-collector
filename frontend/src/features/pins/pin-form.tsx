/** Shared pin form for Add and Edit (requirements 7.4). */

import { zodResolver } from "@hookform/resolvers/zod";
import { AlertTriangle } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { Controller, useForm, type UseFormReturn } from "react-hook-form";
import { Link } from "react-router";
import { z } from "zod";

import { ApiError } from "@/api/http";
import { useSimilarPins, type Option } from "@/api/queries";
import type { PinDetail, PinWrite } from "@/api/types";
import { EntityPicker } from "@/components/entity-picker";
import { FieldError, Input, Label, Textarea } from "@/components/ui/input";
import { SectionLabel } from "@/components/ui/misc";
import { placeLabel, todayIso } from "@/lib/format";

const option = z.custom<Option>();

export const pinSchema = z.object({
  name: z.string().trim().min(1, "Give the pin a name").max(200, "Keep it under 200 characters"),
  description: z.string().optional(),
  personal_notes: z.string().optional(),
  acquisition_date: z
    .string()
    .optional()
    .refine((v) => !v || v <= todayIso(), "Acquisition date can't be in the future"),
  artist: option.nullable(),
  category: option.nullable(),
  themes: z.array(option),
  event: option.nullable(),
  location: option.nullable(),
  display: option.nullable(),
});
export type PinFormValues = z.infer<typeof pinSchema>;

export const emptyValues: PinFormValues = {
  name: "",
  description: "",
  personal_notes: "",
  acquisition_date: "",
  artist: null,
  category: null,
  themes: [],
  event: null,
  location: null,
  display: null,
};

export function valuesFromPin(pin: PinDetail): PinFormValues {
  const ref = (r: { id: string; name: string } | null) => (r ? { id: r.id, label: r.name } : null);
  return {
    name: pin.name,
    description: pin.description ?? "",
    personal_notes: pin.personal_notes ?? "",
    acquisition_date: pin.acquisition_date ?? "",
    artist: ref(pin.artist),
    category: ref(pin.category),
    themes: pin.themes.map((t) => ({ id: t.id, label: t.name })),
    event: ref(pin.event),
    location: pin.acquisition_location ? { id: pin.acquisition_location.id, label: placeLabel(pin.acquisition_location) } : null,
    display: ref(pin.display_location),
  };
}

const blank = (s?: string) => (s && s.trim() ? s.trim() : null);

export function toPayload(v: PinFormValues): PinWrite {
  return {
    name: v.name.trim(),
    description: blank(v.description),
    personal_notes: blank(v.personal_notes),
    acquisition_date: v.acquisition_date || null,
    artist_id: v.artist?.id ?? null,
    category_id: v.category?.id ?? null,
    theme_ids: v.themes.map((t) => t.id),
    event_id: v.event?.id ?? null,
    acquisition_location_id: v.location?.id ?? null,
    display_location_id: v.display?.id ?? null,
  };
}

const FIELD_FOR: Record<string, keyof PinFormValues> = {
  name: "name",
  description: "description",
  personal_notes: "personal_notes",
  acquisition_date: "acquisition_date",
  artist_id: "artist",
  category_id: "category",
  theme_ids: "themes",
  event_id: "event",
  acquisition_location_id: "location",
  display_location_id: "display",
};

/** Puts API field errors onto the matching inputs; returns true if any were mapped. */
export function applyServerErrors(form: UseFormReturn<PinFormValues>, err: unknown): boolean {
  if (!(err instanceof ApiError)) return false;
  let mapped = false;
  for (const [field, message] of Object.entries(err.body.fields)) {
    const target = FIELD_FOR[field];
    if (target) {
      form.setError(target, { message });
      mapped = true;
    }
  }
  return mapped;
}

export function usePinForm(defaults: PinFormValues) {
  return useForm<PinFormValues>({ resolver: zodResolver(pinSchema), defaultValues: defaults, mode: "onTouched" });
}

function Field({ label, htmlFor, error, children }: { label: string; htmlFor?: string; error?: string; children: ReactNode }) {
  return (
    <div className="space-y-1.5">
      <Label htmlFor={htmlFor}>{label}</Label>
      {children}
      <FieldError message={error} />
    </div>
  );
}

function SimilarHint({ name, excludeId }: { name: string; excludeId?: string }) {
  const [debounced, setDebounced] = useState(name);
  useEffect(() => {
    const t = setTimeout(() => setDebounced(name), 400);
    return () => clearTimeout(t);
  }, [name]);
  const similar = useSimilarPins(debounced, excludeId);
  if (!similar.data?.length) return null;
  return (
    <div className="flex gap-2 rounded-md border border-amber-300/60 bg-amber-50 px-3 py-2 text-xs text-amber-900 dark:border-amber-400/30 dark:bg-amber-950/40 dark:text-amber-200">
      <AlertTriangle className="mt-0.5 size-4 shrink-0" />
      <div>
        Similar pins already in the collection:{" "}
        {similar.data.map((p, i) => (
          <span key={p.id}>
            {i > 0 && ", "}
            <Link to={`/pins/${p.id}`} target="_blank" className="font-medium underline">
              {p.name}
            </Link>
          </span>
        ))}
        . You can still save this one.
      </div>
    </div>
  );
}

export function PinFields({ form, excludeId }: { form: UseFormReturn<PinFormValues>; excludeId?: string }) {
  const { register, control, formState, watch, setValue, getValues } = form;
  const errors = formState.errors;
  const name = watch("name");

  /** Picking an event fills an empty location (and the date, for one-day events). */
  const onEventPicked = (ev: Option | null) => {
    setValue("event", ev, { shouldDirty: true });
    const detail = ev?.event;
    if (!detail) return;
    if (!getValues("location") && detail.location) {
      setValue("location", { id: detail.location.id, label: placeLabel(detail.location) }, { shouldDirty: true });
    }
    const oneDay = detail.start_date && (!detail.end_date || detail.end_date === detail.start_date);
    if (!getValues("acquisition_date") && oneDay && detail.start_date! <= todayIso()) {
      setValue("acquisition_date", detail.start_date!, { shouldDirty: true });
    }
  };

  return (
    <div className="space-y-6">
      <section className="space-y-4">
        <SectionLabel>Pin</SectionLabel>
        <Field label="Pin name *" htmlFor="name" error={errors.name?.message}>
          <Input id="name" placeholder="e.g. Moon Rabbit" autoComplete="off" {...register("name")} aria-invalid={!!errors.name} />
        </Field>
        <SimilarHint name={name} excludeId={excludeId} />
        <Field label="Artist" htmlFor="artist" error={errors.artist?.message}>
          <Controller
            control={control}
            name="artist"
            render={({ field }) => (
              <EntityPicker id="artist" resource="artists" value={field.value} onChange={field.onChange} placeholder="Search or add an artist…" />
            )}
          />
        </Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Category" htmlFor="category" error={errors.category?.message}>
            <Controller
              control={control}
              name="category"
              render={({ field }) => (
                <EntityPicker id="category" resource="categories" value={field.value} onChange={field.onChange} placeholder="e.g. Animals" />
              )}
            />
          </Field>
          <Field label="Themes" htmlFor="themes" error={errors.themes?.message}>
            <Controller
              control={control}
              name="themes"
              render={({ field }) => (
                <EntityPicker id="themes" resource="themes" multiple value={field.value} onChange={field.onChange} placeholder="e.g. Foxes" />
              )}
            />
          </Field>
        </div>
        <Field label="Description" htmlFor="description">
          <Textarea id="description" rows={2} placeholder="What's on it?" {...register("description")} />
        </Field>
      </section>

      <section className="space-y-4">
        <SectionLabel>Acquisition</SectionLabel>
        <Field label="Event" htmlFor="event" error={errors.event?.message}>
          <Controller
            control={control}
            name="event"
            render={({ field }) => (
              <EntityPicker id="event" resource="events" value={field.value} onChange={onEventPicked} placeholder="e.g. Fan Expo 2023" />
            )}
          />
        </Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Acquisition location" htmlFor="location" error={errors.location?.message}>
            <Controller
              control={control}
              name="location"
              render={({ field }) => (
                <EntityPicker id="location" resource="locations" value={field.value} onChange={field.onChange} placeholder="Shop, venue or city" />
              )}
            />
          </Field>
          <Field label="Acquisition date" htmlFor="acquisition_date" error={errors.acquisition_date?.message}>
            <Input id="acquisition_date" type="date" max={todayIso()} {...register("acquisition_date")} aria-invalid={!!errors.acquisition_date} />
          </Field>
        </div>
      </section>

      <section className="space-y-4">
        <SectionLabel>Where it lives</SectionLabel>
        <Field label="Display location" htmlFor="display" error={errors.display?.message}>
          <Controller
            control={control}
            name="display"
            render={({ field }) => (
              <EntityPicker
                id="display"
                resource="displays"
                allowCreate={false}
                value={field.value}
                onChange={field.onChange}
                placeholder="Choose a banner, board…"
              />
            )}
          />
        </Field>
        <Field label="Personal notes" htmlFor="personal_notes">
          <Textarea id="personal_notes" rows={3} placeholder="e.g. Bought from the artist at her booth" {...register("personal_notes")} />
        </Field>
      </section>
    </div>
  );
}
