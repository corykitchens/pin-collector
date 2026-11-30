/** Acquisition locations and events (requirements 7.7). */

import { useCallback, useState } from "react";

import { useCountries, useLookupList, useSaveLookup, type Option } from "@/api/queries";
import type { Event, Location } from "@/api/types";
import { EntityPicker } from "@/components/entity-picker";
import { Dialog } from "@/components/ui/dialog";
import { FieldError, Label } from "@/components/ui/input";
import { ErrorNote } from "@/components/ui/misc";
import { formatDate, placeLabel } from "@/lib/format";

import {
  DeleteAction,
  DeleteDialog,
  Field,
  FormFooter,
  ListRow,
  ManageShell,
  Notice,
  ViewPinsLink,
  formErrors,
  orNull,
  pinsHref,
  plural,
  useDebounced,
} from "./shared";

// ---------------------------------------------------------------- locations

function locationMeta(l: Location): string {
  const place = [l.city !== l.name ? l.city : null, l.region, l.country].filter(Boolean).join(", ");
  const events = l.event_count ? plural(l.event_count, "event") : "";
  return [place, events].filter(Boolean).join(" · ");
}

export function LocationsPage() {
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState("name");
  const q = useDebounced(search);
  const list = useLookupList<Location>("locations", q, sort);
  const [editing, setEditing] = useState<Location | "new" | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const dismiss = useCallback(() => setNotice(null), []);

  return (
    <>
      <ManageShell
        notice={<Notice text={notice} onDismiss={dismiss} />}
        title="Acquisition locations"
        subtitle="Shops, venues, parks and cities where pins came from."
        newLabel="New"
        onNew={() => setEditing("new")}
        search={search}
        onSearch={setSearch}
        placeholder="Search by name or city…"
        sort={sort}
        sortOptions={[["name", "A–Z"], ["pin_count", "Most pins"]]}
        onSort={setSort}
        total={list.data?.total}
        loading={list.isLoading}
        error={list.error}
        emptyTitle="No locations yet"
        emptyText="Add places where pins were bought or found."
      >
        {list.data?.items.map((l) => (
          <ListRow key={l.id} title={l.name} meta={locationMeta(l)} count={l.pin_count} onClick={() => setEditing(l)} />
        ))}
      </ManageShell>
      {editing && (
        <LocationDialog
          location={editing === "new" ? null : editing}
          onClose={() => setEditing(null)}
          onDone={(text) => {
            setEditing(null);
            setNotice(text);
          }}
        />
      )}
    </>
  );
}

function LocationDialog({ location, onClose, onDone }: { location: Location | null; onClose: () => void; onDone: (t: string) => void }) {
  const save = useSaveLookup<Location>("locations");
  const countries = useCountries();
  const [name, setName] = useState(location?.name ?? "");
  const [city, setCity] = useState(location?.city ?? "");
  const [region, setRegion] = useState(location?.region ?? "");
  const [country, setCountry] = useState(location ? (location.country ?? "") : "United States");
  const [description, setDescription] = useState(location?.description ?? "");
  const [deleting, setDeleting] = useState(false);
  const errors = formErrors(save.error);

  const submit = () => {
    if (!name.trim()) return;
    save.mutate(
      {
        id: location?.id,
        body: { name: name.trim(), city: orNull(city), region: orNull(region), country: orNull(country), description: orNull(description) },
      },
      { onSuccess: (l) => onDone(location ? `Saved “${l.name}”.` : `Added “${l.name}”.`) },
    );
  };

  if (location && deleting) {
    return (
      <DeleteDialog
        open
        resource="locations"
        id={location.id}
        name={location.name}
        onClose={() => setDeleting(false)}
        onDeleted={() => onDone(`Deleted “${location.name}”.`)}
      />
    );
  }

  return (
    <Dialog
      open
      onClose={onClose}
      variant="sheet"
      title={location ? "Edit location" : "New location"}
      footer={
        <FormFooter
          onCancel={onClose}
          onSave={submit}
          saving={save.isPending}
          saveLabel={location ? "Save" : "Add"}
          left={location && <DeleteAction onClick={() => setDeleting(true)} />}
        />
      }
    >
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          submit();
        }}
      >
        <Field id="loc-name" label="Name" value={name} onChange={setName} error={errors.fields.name} hint="e.g. Ghibli Museum, Powell's Books, Portland" autoFocus={!location} />
        <div className="grid grid-cols-2 gap-3">
          <Field id="loc-city" label="City" value={city} onChange={setCity} error={errors.fields.city} />
          <Field id="loc-region" label="State / region" value={region} onChange={setRegion} error={errors.fields.region} />
        </div>
        <Field id="loc-country" label="Country" value={country} onChange={setCountry} list="country-options" error={errors.fields.country} />
        <datalist id="country-options">
          {countries.data?.map((c) => <option key={c} value={c} />)}
        </datalist>
        <Field id="loc-description" label="Description (optional)" value={description} onChange={setDescription} multiline />
        {location && (
          <div className="space-y-2">
            <ViewPinsLink href={pinsHref("location_id", location.id)} count={location.pin_count} />
            {location.event_count > 0 && (
              <p className="text-xs text-muted-foreground">Also the location of {plural(location.event_count, "event")}.</p>
            )}
          </div>
        )}
        {errors.message && <ErrorNote>{errors.message}</ErrorNote>}
        <button type="submit" hidden />
      </form>
    </Dialog>
  );
}

// ---------------------------------------------------------------- events

function eventDates(e: Pick<Event, "start_date" | "end_date">): string {
  if (!e.start_date) return "";
  if (!e.end_date || e.end_date === e.start_date) return formatDate(e.start_date);
  return `${formatDate(e.start_date)} – ${formatDate(e.end_date)}`;
}

export function EventsPage() {
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState("start_date");
  const q = useDebounced(search);
  const list = useLookupList<Event>("events", q, sort);
  const [editing, setEditing] = useState<Event | "new" | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const dismiss = useCallback(() => setNotice(null), []);

  return (
    <>
      <ManageShell
        notice={<Notice text={notice} onDismiss={dismiss} />}
        title="Events"
        subtitle="Conventions, festivals and markets."
        newLabel="New"
        onNew={() => setEditing("new")}
        search={search}
        onSearch={setSearch}
        placeholder="Search events…"
        sort={sort}
        sortOptions={[["start_date", "Newest"], ["name", "A–Z"], ["pin_count", "Most pins"]]}
        onSort={setSort}
        total={list.data?.total}
        loading={list.isLoading}
        error={list.error}
        emptyTitle="No events yet"
        emptyText="Add conventions and markets. Include the year in recurring events, e.g. “Sakura-Con 2026”."
      >
        {list.data?.items.map((e) => (
          <ListRow
            key={e.id}
            title={e.name}
            meta={[eventDates(e), e.location ? placeLabel(e.location) : ""].filter(Boolean).join(" · ") || "No date or location yet"}
            count={e.pin_count}
            onClick={() => setEditing(e)}
          />
        ))}
      </ManageShell>
      {editing && (
        <EventDialog
          event={editing === "new" ? null : editing}
          onClose={() => setEditing(null)}
          onDone={(text) => {
            setEditing(null);
            setNotice(text);
          }}
        />
      )}
    </>
  );
}

function EventDialog({ event, onClose, onDone }: { event: Event | null; onClose: () => void; onDone: (t: string) => void }) {
  const save = useSaveLookup<Event>("events");
  const [name, setName] = useState(event?.name ?? "");
  const [start, setStart] = useState(event?.start_date ?? "");
  const [end, setEnd] = useState(event?.end_date ?? "");
  const [location, setLocation] = useState<Option | null>(
    event?.location ? { id: event.location.id, label: placeLabel(event.location) } : null,
  );
  const [description, setDescription] = useState(event?.description ?? "");
  const [deleting, setDeleting] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);
  const errors = formErrors(save.error);

  const submit = () => {
    if (!name.trim()) return;
    if (end && !start) return setLocalError("Add a start date, or clear the end date.");
    if (start && end && end < start) return setLocalError("The end date is before the start date.");
    setLocalError(null);
    save.mutate(
      {
        id: event?.id,
        body: {
          name: name.trim(),
          start_date: start || null,
          end_date: end || null,
          location_id: location?.id ?? null,
          description: orNull(description),
        },
      },
      { onSuccess: (ev) => onDone(event ? `Saved “${ev.name}”.` : `Added “${ev.name}”.`) },
    );
  };

  if (event && deleting) {
    return (
      <DeleteDialog
        open
        resource="events"
        id={event.id}
        name={event.name}
        onClose={() => setDeleting(false)}
        onDeleted={() => onDone(`Deleted “${event.name}”.`)}
      />
    );
  }

  return (
    <Dialog
      open
      onClose={onClose}
      variant="sheet"
      title={event ? "Edit event" : "New event"}
      footer={
        <FormFooter
          onCancel={onClose}
          onSave={submit}
          saving={save.isPending}
          saveLabel={event ? "Save" : "Add"}
          left={event && <DeleteAction onClick={() => setDeleting(true)} />}
        />
      }
    >
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          submit();
        }}
      >
        <Field
          id="event-name"
          label="Name"
          value={name}
          onChange={setName}
          error={errors.fields.name}
          hint="Include the year for recurring events, e.g. “Kumoricon 2024”."
          autoFocus={!event}
        />
        <div className="grid grid-cols-2 gap-3">
          <Field id="event-start" label="Start date" type="date" value={start} onChange={setStart} error={errors.fields.start_date} />
          <Field id="event-end" label="End date" type="date" value={end} onChange={setEnd} error={errors.fields.end_date} />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="event-location">Location</Label>
          <EntityPicker id="event-location" resource="locations" value={location} onChange={setLocation} placeholder="Search or add a location…" />
          <FieldError message={errors.fields.location_id} />
        </div>
        <Field id="event-description" label="Description (optional)" value={description} onChange={setDescription} multiline />
        {event && <ViewPinsLink href={pinsHref("event_id", event.id)} count={event.pin_count} />}
        {(localError || errors.message) && <ErrorNote>{localError ?? errors.message}</ErrorNote>}
        <button type="submit" hidden />
      </form>
    </Dialog>
  );
}
