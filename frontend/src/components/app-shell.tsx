/** Bottom navigation on phones, left sidebar on desktop (requirements 7.1). */

import { BarChart3, Grid2x2, LayoutPanelTop, MoreHorizontal, Plus } from "lucide-react";
import { NavLink, Outlet, ScrollRestoration } from "react-router";

import { cn } from "@/lib/utils";

const NAV = [
  { to: "/pins", label: "Collection", icon: Grid2x2 },
  { to: "/dashboard", label: "Dashboard", icon: BarChart3 },
  { to: "/add", label: "Add", icon: Plus, primary: true },
  { to: "/displays", label: "Displays", icon: LayoutPanelTop },
  { to: "/more", label: "More", icon: MoreHorizontal },
];

const MANAGE = [
  { to: "/artists", label: "Artists" },
  { to: "/categories", label: "Categories" },
  { to: "/themes", label: "Themes" },
  { to: "/locations", label: "Locations" },
  { to: "/events", label: "Events" },
  { to: "/settings", label: "Settings" },
];

export function AppShell() {
  return (
    <div className="min-h-dvh md:flex">
      <Sidebar />
      <main className="pb-nav mx-auto w-full max-w-6xl px-4 pt-4 md:pb-10 md:pl-8 md:pr-8 md:pt-8">
        <Outlet />
      </main>
      <BottomNav />
      <ScrollRestoration />
    </div>
  );
}

function Brand() {
  return (
    <div className="flex items-baseline gap-1 px-3 text-lg font-bold tracking-tight">
      <span className="text-primary">PIN</span>
      <span className="text-sm">COLLECTOR</span>
    </div>
  );
}

function Sidebar() {
  return (
    <aside className="sticky top-0 hidden h-dvh w-60 shrink-0 flex-col gap-6 border-r bg-card px-3 py-6 md:flex">
      <Brand />
      <nav className="flex flex-col gap-1">
        {NAV.filter((n) => n.to !== "/more").map(({ to, label, icon: Icon, primary }) => (
          <NavLink
            key={to}
            to={to}
            className={({ isActive }) =>
              cn(
                "flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium",
                primary && !isActive && "bg-primary text-primary-foreground hover:bg-primary/90",
                isActive ? "bg-primary-soft text-primary" : !primary && "hover:bg-muted",
              )
            }
          >
            <Icon className="size-4" />
            {primary ? "Add pin" : label}
          </NavLink>
        ))}
      </nav>
      <div>
        <p className="px-3 pb-1 text-xs font-semibold uppercase tracking-wide text-muted-foreground">Manage</p>
        <nav className="flex flex-col">
          {MANAGE.map(({ to, label }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                cn("rounded-md px-3 py-1.5 text-sm", isActive ? "text-primary font-medium" : "hover:bg-muted")
              }
            >
              {label}
            </NavLink>
          ))}
        </nav>
      </div>
    </aside>
  );
}

function BottomNav() {
  return (
    <nav className="safe-bottom fixed inset-x-0 bottom-0 z-30 border-t bg-card/95 backdrop-blur md:hidden">
      <ul className="grid grid-cols-5">
        {NAV.map(({ to, label, icon: Icon, primary }) => (
          <li key={to}>
            <NavLink
              to={to}
              className={({ isActive }) =>
                cn(
                  "flex h-16 flex-col items-center justify-center gap-1 text-[11px]",
                  isActive ? "text-primary font-semibold" : "text-muted-foreground",
                )
              }
            >
              {primary ? (
                <span className="-mt-1 flex size-10 items-center justify-center rounded-full bg-primary text-primary-foreground shadow">
                  <Icon className="size-5" />
                </span>
              ) : (
                <Icon className="size-5" />
              )}
              {label}
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  );
}
