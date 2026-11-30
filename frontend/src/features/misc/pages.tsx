/** Settings basics, the More menu, and placeholders for screens built in later steps. */

import { ChevronRight, Construction } from "lucide-react";
import type { ReactNode } from "react";
import { Link, useNavigate } from "react-router";

import { useLogout, useMe } from "@/api/queries";
import { Button } from "@/components/ui/button";
import { Card, EmptyState, SectionLabel } from "@/components/ui/misc";
import { DataSection } from "@/features/settings/data-section";
import { useDefaultSort, useGalleryLayout, useTheme, type PinSortKey } from "@/lib/preferences";
import { cn } from "@/lib/utils";

export function PageHeader({ title, subtitle, action }: { title: string; subtitle?: string; action?: ReactNode }) {
  return (
    <div className="mb-4 flex items-start justify-between gap-3">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">{title}</h1>
        {subtitle && <p className="text-sm text-muted-foreground">{subtitle}</p>}
      </div>
      {action}
    </div>
  );
}

export function ComingSoon({ title }: { title: string }) {
  return (
    <>
      <PageHeader title={title} />
      <Card>
        <EmptyState icon={<Construction />} title="Coming in the next build step">
          The API for this screen is ready; the screen itself is next on the list.
        </EmptyState>
      </Card>
    </>
  );
}

const MORE = [
  { to: "/artists", label: "Artists" },
  { to: "/categories", label: "Categories" },
  { to: "/themes", label: "Themes" },
  { to: "/locations", label: "Acquisition locations" },
  { to: "/events", label: "Events" },
  { to: "/settings", label: "Settings" },
];

export function MorePage() {
  return (
    <>
      <PageHeader title="More" />
      <Card className="divide-y">
        {MORE.map(({ to, label }) => (
          <Link key={to} to={to} className="flex items-center justify-between px-4 py-3.5 hover:bg-muted">
            {label}
            <ChevronRight className="size-4 text-muted-foreground" />
          </Link>
        ))}
      </Card>
    </>
  );
}

function Segmented<T extends string>({ value, options, onChange }: { value: T; options: [T, string][]; onChange: (v: T) => void }) {
  return (
    <div className="inline-flex rounded-md border bg-muted p-0.5">
      {options.map(([v, label]) => (
        <button
          key={v}
          type="button"
          onClick={() => onChange(v)}
          className={cn("rounded px-3 py-1.5 text-sm", value === v ? "bg-card font-medium shadow-sm" : "text-muted-foreground")}
        >
          {label}
        </button>
      ))}
    </div>
  );
}

export function SettingsPage() {
  const [theme, setTheme] = useTheme();
  const [layout, setLayout] = useGalleryLayout();
  const [sort, setSort] = useDefaultSort();
  const me = useMe();
  const logout = useLogout();
  const navigate = useNavigate();

  return (
    <>
      <PageHeader title="Settings" subtitle="Preferences are saved on this device." />
      <div className="space-y-4">
        <Card className="space-y-4 p-4">
          <SectionLabel>Appearance</SectionLabel>
          <Segmented value={theme} onChange={setTheme} options={[["system", "System"], ["light", "Light"], ["dark", "Dark"]]} />
        </Card>
        <Card className="space-y-4 p-4">
          <SectionLabel>Collection</SectionLabel>
          <div className="space-y-2">
            <p className="text-sm">Gallery layout</p>
            <Segmented value={layout} onChange={setLayout} options={[["cards", "Cards"], ["compact", "Compact grid"]]} />
          </div>
          <div className="space-y-2">
            <p className="text-sm">Default sort</p>
            <select
              value={sort}
              onChange={(e) => setSort(e.target.value as PinSortKey)}
              className="h-10 rounded-md border border-input bg-card px-3 text-sm"
            >
              <option value="recent">Recently added</option>
              <option value="acquired">Acquisition date</option>
              <option value="name">Name</option>
              <option value="artist">Artist</option>
              <option value="category">Category</option>
            </select>
          </div>
        </Card>
        <DataSection />
        <Card className="space-y-3 p-4">
          <SectionLabel>Account</SectionLabel>
          <p className="text-sm text-muted-foreground">Signed in as {me.data?.email}</p>
          <Button
            variant="outline"
            onClick={() => logout.mutate(undefined, { onSettled: () => navigate("/login", { replace: true }) })}
          >
            Sign out
          </Button>
          <p className="text-xs text-muted-foreground">Password and signed-in devices arrive in a later step.</p>
        </Card>
      </div>
    </>
  );
}
