/** "2023-08-15" -> "August 15, 2023" (dates are calendar dates; no time-zone shifting). */
export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "";
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString(undefined, { year: "numeric", month: "long", day: "numeric" });
}

export function todayIso(): string {
  const now = new Date();
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

export function placeLabel(loc: { name: string; city?: string | null } | null | undefined): string {
  if (!loc) return "";
  return loc.city && loc.city !== loc.name ? `${loc.name} — ${loc.city}` : loc.name;
}
