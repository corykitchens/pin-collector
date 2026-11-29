import { describe, expect, it } from "vitest";

import { fitWithin, outputName, outputType } from "@/lib/image-resize";

import {
  activeFilterCount,
  clearFilters,
  filtersFromParams,
  paramsFromFilters,
  toggleListValue,
  withDefaults,
} from "./filters";

describe("gallery filters <-> URL", () => {
  it("round-trips every kind of filter", () => {
    const qs = "q=fox&category_id=a&category_id=b&theme_id=t1&theme_match=all&no_artist=true&sort=name";
    const f = filtersFromParams(new URLSearchParams(qs));
    expect(f).toEqual({
      q: "fox",
      category_id: ["a", "b"],
      theme_id: ["t1"],
      theme_match: "all",
      no_artist: true,
      sort: "name",
    });
    expect(filtersFromParams(paramsFromFilters(f))).toEqual(f);
  });

  it("ignores junk values", () => {
    const f = filtersFromParams(new URLSearchParams("sort=bogus&no_artist=yes&q=%20%20"));
    expect(f).toEqual({});
  });

  it("drops theme_match when no themes are selected", () => {
    expect(paramsFromFilters({ theme_match: "all" }).toString()).toBe("");
  });

  it("counts, toggles and clears", () => {
    let f = toggleListValue({ q: "x", sort: "name" }, "artist_id", "a1");
    f = toggleListValue(f, "theme_id", "t1");
    f = { ...f, needs_photo: true };
    expect(activeFilterCount(f)).toBe(3);
    f = toggleListValue(f, "artist_id", "a1");
    expect(f.artist_id).toBeUndefined();
    expect(clearFilters(f)).toEqual({ q: "x", sort: "name" });
  });

  it("applies the sort default", () => {
    expect(withDefaults({}, "recent").sort).toBe("recent");
    expect(withDefaults({ q: "fox" }, "recent").sort).toBe("relevance");
    expect(withDefaults({ q: "fox", sort: "name" }, "recent").sort).toBe("name");
  });
});

describe("image resize helpers", () => {
  it("fits the long edge within 2560", () => {
    expect(fitWithin(4032, 3024)).toEqual({ width: 2560, height: 1920 });
    expect(fitWithin(3024, 4032)).toEqual({ width: 1920, height: 2560 });
    expect(fitWithin(800, 600)).toEqual({ width: 800, height: 600 });
  });

  it("keeps PNG, converts everything else to JPEG", () => {
    expect(outputType("image/png")).toBe("image/png");
    expect(outputType("image/heic")).toBe("image/jpeg");
    expect(outputName("IMG_1234.HEIC", "image/jpeg")).toBe("IMG_1234.jpg");
  });
});
