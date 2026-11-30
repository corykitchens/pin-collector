/** Categories and themes: list, create, rename/describe, merge, delete (requirements 7.7). */

import { useCallback, useState } from "react";

import { useLookupList, useSaveLookup } from "@/api/queries";
import type { Term } from "@/api/types";
import { Dialog } from "@/components/ui/dialog";
import { ErrorNote } from "@/components/ui/misc";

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
  ViewPinsLink,
  formErrors,
  orNull,
  pinsHref,
  plural,
  useDebounced,
} from "./shared";

type TermResource = "categories" | "themes";

const COPY: Record<TermResource, { title: string; one: string; subtitle: string; key: "category_id" | "theme_id"; empty: string }> = {
  categories: {
    title: "Categories",
    one: "category",
    subtitle: "Broad buckets. Each pin has one.",
    key: "category_id",
    empty: "Categories are broad buckets like Animals or Travel. Each pin gets one.",
  },
  themes: {
    title: "Themes",
    one: "theme",
    subtitle: "Specific subjects. A pin can have many.",
    key: "theme_id",
    empty: "Themes are specific subjects like Foxes or Studio Ghibli. A pin can have several.",
  },
};

export function TermsPage({ resource }: { resource: TermResource }) {
  const copy = COPY[resource];
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState("name");
  const q = useDebounced(search);
  const list = useLookupList<Term>(resource, q, sort);
  const [editing, setEditing] = useState<Term | "new" | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const dismiss = useCallback(() => setNotice(null), []);

  return (
    <>
      <ManageShell
        notice={<Notice text={notice} onDismiss={dismiss} />}
        title={copy.title}
        subtitle={copy.subtitle}
        newLabel="New"
        onNew={() => setEditing("new")}
        search={search}
        onSearch={setSearch}
        placeholder={`Search ${resource}…`}
        sort={sort}
        sortOptions={[["name", "A–Z"], ["pin_count", "Most pins"]]}
        onSort={setSort}
        total={list.data?.total}
        loading={list.isLoading}
        error={list.error}
        emptyTitle={`No ${resource} yet`}
        emptyText={copy.empty}
      >
        {list.data?.items.map((t) => (
          <ListRow key={t.id} title={t.name} meta={t.description} count={t.pin_count} onClick={() => setEditing(t)} />
        ))}
      </ManageShell>
      {editing && (
        <TermDialog
          resource={resource}
          term={editing === "new" ? null : editing}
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

function TermDialog({
  resource, term, onClose, onDone,
}: {
  resource: TermResource;
  term: Term | null;
  onClose: () => void;
  onDone: (notice: string) => void;
}) {
  const copy = COPY[resource];
  const save = useSaveLookup<Term>(resource);
  const [name, setName] = useState(term?.name ?? "");
  const [description, setDescription] = useState(term?.description ?? "");
  const [mode, setMode] = useState<"edit" | "merge" | "delete">("edit");
  const errors = formErrors(save.error);

  const submit = () => {
    if (!name.trim()) return;
    save.mutate(
      { id: term?.id, body: { name: name.trim(), description: orNull(description) } },
      { onSuccess: (t) => onDone(term ? `Saved “${t.name}”.` : `Added “${t.name}”.`) },
    );
  };

  if (term && mode === "merge") {
    return (
      <MergeDialog
        open
        resource={resource}
        id={term.id}
        name={term.name}
        pinCount={term.pin_count}
        onClose={() => setMode("edit")}
        onMerged={(into, moved) => onDone(`Merged “${term.name}” into “${into.label}” (${plural(moved, "pin")} moved).`)}
      />
    );
  }
  if (term && mode === "delete") {
    return (
      <DeleteDialog
        open
        resource={resource}
        id={term.id}
        name={term.name}
        onClose={() => setMode("edit")}
        onDeleted={() => onDone(`Deleted “${term.name}”.`)}
      />
    );
  }

  return (
    <Dialog
      open
      onClose={onClose}
      title={term ? `Edit ${copy.one}` : `New ${copy.one}`}
      footer={
        <FormFooter
          onCancel={onClose}
          onSave={submit}
          saving={save.isPending}
          saveLabel={term ? "Save" : "Add"}
          left={
            term && (
              <>
                <MergeAction onClick={() => setMode("merge")} />
                <DeleteAction onClick={() => setMode("delete")} />
              </>
            )
          }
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
        <Field id="term-name" label="Name" value={name} onChange={setName} error={errors.fields.name} autoFocus={!term} />
        <Field id="term-description" label="Description (optional)" value={description} onChange={setDescription} multiline />
        {term && <ViewPinsLink href={pinsHref(copy.key, term.id)} count={term.pin_count} />}
        {errors.message && <ErrorNote>{errors.message}</ErrorNote>}
        <button type="submit" hidden />
      </form>
    </Dialog>
  );
}
