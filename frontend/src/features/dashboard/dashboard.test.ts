import { describe, expect, it } from "vitest";

import { bucketHref } from "./dashboard-page";

const b = (over: Partial<{ id: string | null; label: string; count: number; is_other: boolean }>) => ({
  id: "id1",
  label: "x",
  count: 1,
  is_other: false,
  ...over,
});

describe("dashboard bar links", () => {
  it("opens the gallery filtered to the bucket", () => {
    expect(bucketHref("theme", b({}))).toBe("/pins?theme_id=id1");
    expect(bucketHref("artist", b({}))).toBe("/pins?artist_id=id1");
  });
  it("sends empty buckets to the tidy-up filters", () => {
    expect(bucketHref("category", b({ id: null }))).toBe("/pins?no_category=true");
    expect(bucketHref("artist", b({ id: null }))).toBe("/pins?no_artist=true");
  });
  it("sends Other to the full list", () => {
    expect(bucketHref("theme", b({ id: null, is_other: true }))).toBe("/themes");
  });
});
