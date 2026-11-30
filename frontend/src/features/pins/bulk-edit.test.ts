import { describe, expect, it } from "vitest";

import { buildChanges } from "./bulk-edit";

const keep = { mode: "keep" as const, value: null };
const fields = {
  artist_id: keep,
  category_id: keep,
  event_id: keep,
  acquisition_location_id: keep,
};

describe("bulk edit changes", () => {
  it("is null when nothing changes", () => {
    expect(buildChanges(fields, [], [])).toBeNull();
  });

  it("sends only set and cleared fields", () => {
    const plan = buildChanges(
      {
        ...fields,
        artist_id: { mode: "set", value: { id: "a1", label: "Mika" } },
        event_id: { mode: "clear", value: null },
        category_id: { mode: "set", value: null }, // set but nothing picked: ignored
      },
      [],
      [],
    );
    expect(plan?.changes).toEqual({ artist_id: "a1", event_id: null });
    expect(plan?.summary).toEqual(["Artist: Mika", "No event"]);
  });

  it("adds and removes themes, removal winning over a clash", () => {
    const fox = { id: "t1", label: "Foxes" };
    const cute = { id: "t2", label: "Cute" };
    const plan = buildChanges(fields, [fox, cute], [cute]);
    expect(plan?.changes).toEqual({ add_theme_ids: ["t1"], remove_theme_ids: ["t2"] });
  });
});
