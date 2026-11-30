/** Dashboard (requirements 7.5, without displays): summary tiles, distributions, recently added.
 * Every tile, bar and pin opens the matching view of the collection. */

import { ChevronRight, ImageOff } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router";

import { errorMessage } from "@/api/http";
import { useDistribution, usePinList, useStatsSummary } from "@/api/queries";
import type { Bucket, DistributionBy } from "@/api/types";
import { PinGrid } from "@/components/pin-card";
import { Card, EmptyState, ErrorNote, PageSpinner, SectionLabel } from "@/components/ui/misc";
import { PageHeader } from "@/features/misc/pages";
import { useGalleryLayout } from "@/lib/preferences";
import { cn } from "@/lib/utils";

const RECENT = { sort: "recent" as const };

export function DashboardPage() {
  const summary = useStatsSummary();
  const s = summary.data;

  if (summary.isPending) return <PageSpinner />;
  if (summary.isError || !s) return <ErrorNote>{errorMessage(summary.error)}</ErrorNote>;

  if (s.total_pins === 0) {
    return (
      <>
        <PageHeader title="Dashboard" />
        <Card>
          <EmptyState title="Nothing to chart yet">
            <Link to="/add" className="text-primary underline">
              Add your first pin
            </Link>
          </EmptyState>
        </Card>
      </>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader title="Dashboard" />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Tile to="/pins" label="Pins" value={s.total_pins} sub={s.added_this_month ? `+${s.added_this_month} this month` : "None added this month"} />
        <Tile
          to="/artists"
          label="Artists"
          value={s.artists}
          sub={s.pins_without_artist ? `${s.pins_without_artist} pins without an artist` : "Every pin has an artist"}
          subTo={s.pins_without_artist ? "/pins?no_artist=true" : undefined}
        />
        <Tile
          to="/categories"
          label="Categories"
          value={s.categories_in_use}
          sub={s.pins_without_category ? `${s.pins_without_category} uncategorised` : "Every pin has a category"}
          subTo={s.pins_without_category ? "/pins?no_category=true" : undefined}
        />
        <Tile to="/themes" label="Themes" value={s.themes_in_use} sub="in use" />
      </div>

      {s.pins_needing_photo > 0 && (
        <Link
          to="/pins?needs_photo=true"
          className="flex items-center gap-3 rounded-lg border border-dashed px-4 py-3 text-sm hover:bg-muted"
        >
          <ImageOff className="size-5 text-muted-foreground" />
          <span className="flex-1">
            <strong>{s.pins_needing_photo}</strong> {s.pins_needing_photo === 1 ? "pin needs" : "pins need"} a photo
          </span>
          <ChevronRight className="size-4 text-muted-foreground" />
        </Link>
      )}

      <div className="grid gap-4 lg:grid-cols-2">
        <Chart by="category" title="Pins by category" />
        <Chart by="theme" title="Top themes" note="A pin can have several themes, so these overlap." />
        <Chart by="artist" title="Top artists" />
      </div>

      <RecentlyAdded />
    </div>
  );
}

function Tile({ to, label, value, sub, subTo }: { to: string; label: string; value: number; sub: string; subTo?: string }) {
  return (
    <Card className="relative p-4 hover:bg-muted/50">
      <Link to={to} className="absolute inset-0 rounded-lg" aria-label={`${label}: ${value}`} />
      <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">{label}</p>
      <p className="mt-1 text-3xl font-bold tabular-nums">{value}</p>
      {subTo ? (
        <Link to={subTo} className="relative text-xs text-primary hover:underline">
          {sub}
        </Link>
      ) : (
        <p className="text-xs text-muted-foreground">{sub}</p>
      )}
    </Card>
  );
}

/** Where a bar leads: the gallery filtered to that bucket. "Other" goes to the full list. */
export function bucketHref(by: DistributionBy, b: Bucket): string | null {
  const list = { category: "/categories", theme: "/themes", artist: "/artists" }[by];
  if (b.is_other) return list;
  if (b.id) return `/pins?${by}_id=${b.id}`;
  if (by === "category") return "/pins?no_category=true";
  if (by === "artist") return "/pins?no_artist=true";
  return null;
}

function Chart({ by, title, note }: { by: DistributionBy; title: string; note?: string }) {
  const dist = useDistribution(by);
  const d = dist.data;
  const max = Math.max(1, ...(d?.buckets.map((b) => b.count) ?? [1]));

  return (
    <Card className="space-y-3 p-4">
      <div>
        <SectionLabel>{title}</SectionLabel>
        {note && <p className="text-xs text-muted-foreground">{note}</p>}
      </div>
      {dist.isPending ? (
        <PageSpinner />
      ) : dist.isError || !d ? (
        <ErrorNote>{errorMessage(dist.error)}</ErrorNote>
      ) : d.buckets.length === 0 ? (
        <p className="text-sm text-muted-foreground">Nothing yet.</p>
      ) : (
        <ul className="space-y-1">
          {d.buckets.map((b) => (
            <li key={`${b.id ?? b.label}-${b.is_other}`}>
              <Bar
                href={bucketHref(by, b)}
                label={b.label}
                count={b.count}
                width={(b.count / max) * 100}
                percent={d.sums_to_total && d.total_pins ? Math.round((b.count / d.total_pins) * 100) : null}
                muted={b.id === null}
              />
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

function Bar({ href, label, count, width, percent, muted }: { href: string | null; label: string; count: number; width: number; percent: number | null; muted: boolean }) {
  const body: ReactNode = (
    <>
      <div className="flex items-baseline justify-between gap-2 text-sm">
        <span className={cn("truncate", muted && "italic text-muted-foreground")}>{label}</span>
        <span className="shrink-0 tabular-nums text-muted-foreground">
          {count}
          {percent !== null && <span className="ml-1 text-xs">({percent}%)</span>}
        </span>
      </div>
      <div className="mt-1 h-2 overflow-hidden rounded-full bg-muted">
        <div className={cn("h-full rounded-full", muted ? "bg-muted-foreground/40" : "bg-primary")} style={{ width: `${Math.max(width, 2)}%` }} />
      </div>
    </>
  );
  return href ? (
    <Link to={href} className="block rounded-md px-2 py-1.5 hover:bg-muted">
      {body}
    </Link>
  ) : (
    <div className="px-2 py-1.5">{body}</div>
  );
}

function RecentlyAdded() {
  const [layout] = useGalleryLayout();
  const recent = usePinList(RECENT);
  const pins = recent.data?.pages[0]?.items.slice(0, 8) ?? [];
  return (
    <section className="space-y-2">
      <div className="flex items-center justify-between">
        <SectionLabel>Recently added</SectionLabel>
        <Link to="/pins?sort=recent" className="text-sm text-primary hover:underline">
          See all
        </Link>
      </div>
      {recent.isPending ? (
        <PageSpinner />
      ) : (
        <PinGrid pins={pins} layout={layout} hasMore={false} loadingMore={false} onLoadMore={() => {}} />
      )}
    </section>
  );
}
