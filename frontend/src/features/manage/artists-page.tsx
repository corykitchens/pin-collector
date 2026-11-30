/** Artist directory and profile (requirements 7.7). Avatars come in a later step. */

import { ArrowDown, ArrowLeft, ArrowUp, ExternalLink, Pencil, Plus, X } from "lucide-react";
import { useCallback, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { errorMessage } from "@/api/http";
import { useArtist, useLookupList, usePinList, useSaveLookup, useSetArtistLinks } from "@/api/queries";
import type { ArtistDetail, ArtistSummary } from "@/api/types";
import { PinGrid } from "@/components/pin-card";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Input, Label } from "@/components/ui/input";
import { Card, EmptyState, ErrorNote, PageSpinner, SectionLabel } from "@/components/ui/misc";
import { useBack } from "@/features/pins/pin-detail-page";
import { useGalleryLayout } from "@/lib/preferences";

import {
  DeleteAction,
  DeleteDialog,
  Field,
  FormFooter,
  ListRow,
  ManageShell,
  MergeAction,
  MergeDialog,
  Notice,
  formErrors,
  orNull,
  pinsHref,
  plural,
  useDebounced,
} from "./shared";

function Avatar({ artist, size = "size-9" }: { artist: Pick<ArtistSummary, "name" | "profile_image_url">; size?: string }) {
  return artist.profile_image_url ? (
    <img src={artist.profile_image_url} alt="" className={`${size} shrink-0 rounded-full object-cover`} />
  ) : (
    <span className={`${size} flex shrink-0 items-center justify-center rounded-full bg-muted text-sm font-semibold text-muted-foreground`}>
      {artist.name.trim().charAt(0).toUpperCase()}
    </span>
  );
}

// ---------------------------------------------------------------- directory

export function ArtistsPage() {
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState("name");
  const q = useDebounced(search);
  const list = useLookupList<ArtistSummary>("artists", q, sort);
  const [creating, setCreating] = useState(false);
  const navigate = useNavigate();

  return (
    <>
      <ManageShell
        title="Artists"
        subtitle="Makers and brands."
        newLabel="New"
        onNew={() => setCreating(true)}
        search={search}
        onSearch={setSearch}
        placeholder="Search artists…"
        sort={sort}
        sortOptions={[["name", "A–Z"], ["pin_count", "Most pins"]]}
        onSort={setSort}
        total={list.data?.total}
        loading={list.isLoading}
        error={list.error}
        emptyTitle="No artists yet"
        emptyText="Add the artists and brands who made your pins."
      >
        {list.data?.items.map((a) => (
          <ListRow key={a.id} title={a.name} count={a.pin_count} leading={<Avatar artist={a} />} to={`/artists/${a.id}`} />
        ))}
      </ManageShell>
      {creating && (
        <ArtistFormDialog artist={null} onClose={() => setCreating(false)} onSaved={(a) => navigate(`/artists/${a.id}`)} />
      )}
    </>
  );
}

// ---------------------------------------------------------------- profile

export function ArtistPage() {
  const { id } = useParams();
  const artist = useArtist(id);
  const back = useBack("/artists");

  if (artist.isPending) return <PageSpinner />;
  if (artist.isError || !artist.data) {
    return (
      <Card>
        <EmptyState title="Artist not found">
          <Link to="/artists" className="text-primary underline">
            All artists
          </Link>
        </EmptyState>
      </Card>
    );
  }
  return <ArtistProfile artist={artist.data} onBack={back} />;
}

function ArtistProfile({ artist, onBack }: { artist: ArtistDetail; onBack: () => void }) {
  const navigate = useNavigate();
  const [mode, setMode] = useState<"view" | "edit" | "merge" | "delete">("view");
  const [notice, setNotice] = useState<string | null>(null);
  const dismiss = useCallback(() => setNotice(null), []);
  const [layout] = useGalleryLayout();
  const filters = useMemo(() => ({ artist_id: [artist.id], sort: "name" as const }), [artist.id]);
  const pins = usePinList(filters);
  const items = useMemo(() => pins.data?.pages.flatMap((p) => p.items) ?? [], [pins.data]);
  const loadMore = useCallback(() => {
    if (pins.hasNextPage && !pins.isFetchingNextPage) void pins.fetchNextPage();
  }, [pins]);

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-2">
        <Button variant="ghost" size="sm" onClick={onBack} className="-ml-2">
          <ArrowLeft /> Back
        </Button>
        <div className="flex items-center gap-1">
          <MergeAction onClick={() => setMode("merge")} />
          <DeleteAction onClick={() => setMode("delete")} />
          <Button variant="outline" size="sm" onClick={() => setMode("edit")}>
            <Pencil /> Edit
          </Button>
        </div>
      </div>

      <Notice text={notice} onDismiss={dismiss} />

      <div className="flex items-center gap-4">
        <Avatar artist={artist} size="size-16" />
        <div className="min-w-0">
          <h1 className="truncate text-2xl font-bold tracking-tight">{artist.name}</h1>
          <p className="text-sm text-muted-foreground">{plural(artist.pin_count, "pin")} in the collection</p>
        </div>
      </div>

      {(artist.bio || artist.links.length > 0 || artist.personal_notes) && (
        <Card className="space-y-4 p-4">
          {artist.bio && <p className="whitespace-pre-line text-sm">{artist.bio}</p>}
          {artist.links.length > 0 && (
            <div className="flex flex-wrap gap-2">
              {artist.links.map((l) => (
                <a
                  key={l.id}
                  href={l.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-sm hover:bg-muted"
                >
                  {l.label} <ExternalLink className="size-3.5" />
                </a>
              ))}
            </div>
          )}
          {artist.personal_notes && (
            <div>
              <SectionLabel>Notes</SectionLabel>
              <p className="whitespace-pre-line text-sm">{artist.personal_notes}</p>
            </div>
          )}
        </Card>
      )}

      <div className="space-y-2">
        <div className="flex items-center justify-between">
          <SectionLabel>Pins</SectionLabel>
          {artist.pin_count > 0 && (
            <Link to={pinsHref("artist_id", artist.id)} className="text-sm text-primary hover:underline">
              Open in gallery
            </Link>
          )}
        </div>
        {pins.isLoading ? (
          <PageSpinner />
        ) : items.length ? (
          <PinGrid pins={items} layout={layout} hasMore={!!pins.hasNextPage} loadingMore={pins.isFetchingNextPage} onLoadMore={loadMore} />
        ) : (
          <Card>
            <EmptyState title="No pins yet">Pins you assign to {artist.name} show up here.</EmptyState>
          </Card>
        )}
      </div>

      {mode === "edit" && (
        <ArtistFormDialog
          artist={artist}
          onClose={() => setMode("view")}
          onSaved={() => {
            setMode("view");
            setNotice("Saved.");
          }}
        />
      )}
      {mode === "merge" && (
        <MergeDialog
          open
          resource="artists"
          id={artist.id}
          name={artist.name}
          pinCount={artist.pin_count}
          extra="Links are combined, skipping duplicates."
          onClose={() => setMode("view")}
          onMerged={(into) => navigate(`/artists/${into.id}`, { replace: true })}
        />
      )}
      {mode === "delete" && (
        <DeleteDialog
          open
          resource="artists"
          id={artist.id}
          name={artist.name}
          onClose={() => setMode("view")}
          onDeleted={() => navigate("/artists", { replace: true })}
        />
      )}
    </div>
  );
}

// ---------------------------------------------------------------- form

interface LinkDraft {
  key: number;
  label: string;
  url: string;
}

let draftKey = 0;

function suggestLabel(url: string): string {
  const host = url.replace(/^https?:\/\//i, "").split("/")[0]?.toLowerCase() ?? "";
  const known: [string, string][] = [
    ["etsy", "Etsy"], ["instagram", "Instagram"], ["tiktok", "TikTok"], ["bsky", "Bluesky"],
    ["threads", "Threads"], ["facebook", "Facebook"], ["patreon", "Patreon"], ["kickstarter", "Kickstarter"],
    ["youtube", "YouTube"], ["x.com", "X"], ["twitter", "X"],
  ];
  return known.find(([needle]) => host.includes(needle))?.[1] ?? "Website";
}

function ArtistFormDialog({
  artist, onClose, onSaved,
}: {
  artist: ArtistDetail | null;
  onClose: () => void;
  onSaved: (a: ArtistDetail) => void;
}) {
  const save = useSaveLookup<ArtistDetail>("artists");
  const setLinks = useSetArtistLinks(artist?.id ?? "");
  const [name, setName] = useState(artist?.name ?? "");
  const [bio, setBio] = useState(artist?.bio ?? "");
  const [notes, setNotes] = useState(artist?.personal_notes ?? "");
  const [links, setLinkDrafts] = useState<LinkDraft[]>(
    () => artist?.links.map((l) => ({ key: ++draftKey, label: l.label, url: l.url })) ?? [],
  );
  const [linkError, setLinkError] = useState<string | null>(null);
  const saving = save.isPending || setLinks.isPending;
  const errors = formErrors(save.error ?? setLinks.error);

  const update = (key: number, patch: Partial<LinkDraft>) =>
    setLinkDrafts((ls) => ls.map((l) => (l.key === key ? { ...l, ...patch } : l)));
  const move = (index: number, delta: number) =>
    setLinkDrafts((ls) => {
      const next = [...ls];
      const [item] = next.splice(index, 1);
      next.splice(index + delta, 0, item!);
      return next;
    });

  const cleanLinks = () =>
    links
      .filter((l) => l.url.trim())
      .map((l) => {
        const url = /^https?:\/\//i.test(l.url.trim()) ? l.url.trim() : `https://${l.url.trim()}`;
        return { label: l.label.trim() || suggestLabel(url), url };
      });

  const submit = async () => {
    if (!name.trim()) return;
    setLinkError(null);
    const body = { name: name.trim(), bio: orNull(bio), personal_notes: orNull(notes) };
    try {
      if (!artist) {
        const created = await save.mutateAsync({ body: { ...body, links: cleanLinks() } });
        onSaved(created);
        return;
      }
      const saved = await save.mutateAsync({ id: artist.id, body });
      const next = cleanLinks();
      const same =
        next.length === artist.links.length && next.every((l, i) => l.url === artist.links[i]?.url && l.label === artist.links[i]?.label);
      if (!same) await setLinks.mutateAsync(next);
      onSaved(saved);
    } catch (e) {
      // field errors render from the mutation state; link errors arrive as links.N.url
      const f = formErrors(e).fields;
      const linkField = Object.keys(f).find((k) => k.startsWith("links") || /^\d/.test(k));
      if (linkField) setLinkError("Check the links: each needs a valid web address.");
    }
  };

  return (
    <Dialog
      open
      onClose={onClose}
      variant="sheet"
      title={artist ? "Edit artist" : "New artist"}
      footer={<FormFooter onCancel={onClose} onSave={() => void submit()} saving={saving} saveLabel={artist ? "Save" : "Add"} />}
    >
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          void submit();
        }}
      >
        <Field id="artist-name" label="Name" value={name} onChange={setName} error={errors.fields.name} autoFocus={!artist} />
        <Field id="artist-bio" label="Bio (optional)" value={bio} onChange={setBio} multiline />

        <div className="space-y-2">
          <Label>Links</Label>
          {links.map((l, i) => (
            <div key={l.key} className="flex items-center gap-1.5">
              <Input
                aria-label="Label"
                value={l.label}
                placeholder={l.url ? suggestLabel(l.url) : "Label"}
                onChange={(e) => update(l.key, { label: e.target.value })}
                className="w-28 shrink-0"
              />
              <Input
                aria-label="Web address"
                value={l.url}
                inputMode="url"
                placeholder="https://…"
                onChange={(e) => update(l.key, { url: e.target.value })}
                className="min-w-0 flex-1"
              />
              <div className="flex shrink-0">
                <Button variant="ghost" size="icon" className="size-8" aria-label="Move up" disabled={i === 0} onClick={() => move(i, -1)}>
                  <ArrowUp />
                </Button>
                <Button variant="ghost" size="icon" className="size-8" aria-label="Move down" disabled={i === links.length - 1} onClick={() => move(i, 1)}>
                  <ArrowDown />
                </Button>
                <Button variant="ghost" size="icon" className="size-8" aria-label="Remove link" onClick={() => setLinkDrafts((ls) => ls.filter((x) => x.key !== l.key))}>
                  <X />
                </Button>
              </div>
            </div>
          ))}
          <Button variant="outline" size="sm" onClick={() => setLinkDrafts((ls) => [...ls, { key: ++draftKey, label: "", url: "" }])}>
            <Plus /> Add link
          </Button>
          {linkError && <p className="text-xs text-destructive">{linkError}</p>}
        </div>

        <Field id="artist-notes" label="Personal notes (optional)" value={notes} onChange={setNotes} multiline />
        {errors.message && !linkError && <ErrorNote>{errors.message}</ErrorNote>}
        {setLinks.isError && !linkError && <ErrorNote>{errorMessage(setLinks.error)}</ErrorNote>}
        <button type="submit" hidden />
      </form>
    </Dialog>
  );
}
