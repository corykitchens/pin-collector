import { describe, expect, it } from "vitest";

import { formatBytes, formatRelative } from "./format";

describe("format helpers", () => {
  const now = new Date("2026-11-30T12:00:00Z");
  const ago = (ms: number) => new Date(now.getTime() - ms).toISOString();

  it("relative times", () => {
    expect(formatRelative(ago(30_000), now)).toBe("just now");
    expect(formatRelative(ago(5 * 60_000), now)).toBe("5 min ago");
    expect(formatRelative(ago(3 * 3_600_000), now)).toBe("3 h ago");
    expect(formatRelative(ago(26 * 3_600_000), now)).toBe("yesterday");
    expect(formatRelative(ago(4 * 86_400_000), now)).toBe("4 days ago");
  });

  it("byte sizes", () => {
    expect(formatBytes(512)).toBe("512 B");
    expect(formatBytes(1536)).toBe("1.5 KB");
    expect(formatBytes(193 * 1024 * 1024)).toBe("193 MB");
  });
});
