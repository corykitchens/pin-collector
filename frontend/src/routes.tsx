import { createBrowserRouter, Navigate } from "react-router";

import { AppShell } from "@/components/app-shell";
import { LoginPage, RequireAuth } from "@/features/auth/auth";
import { ComingSoon, MorePage, SettingsPage } from "@/features/misc/pages";
import { ArtistPage, ArtistsPage } from "@/features/manage/artists-page";
import { EventsPage, LocationsPage } from "@/features/manage/places-page";
import { TermsPage } from "@/features/manage/terms-page";
import { AddPinPage, EditPinPage } from "@/features/pins/pin-form-pages";
import { GalleryPage } from "@/features/pins/gallery-page";
import { PinDetailPage } from "@/features/pins/pin-detail-page";

export const router = createBrowserRouter([
  { path: "/login", element: <LoginPage /> },
  {
    element: <RequireAuth />,
    children: [
      {
        element: <AppShell />,
        children: [
          { index: true, element: <Navigate to="/pins" replace /> },
          { path: "pins", element: <GalleryPage /> },
          { path: "pins/:id", element: <PinDetailPage /> },
          { path: "pins/:id/edit", element: <EditPinPage /> },
          { path: "add", element: <AddPinPage /> },
          { path: "add/batch", element: <ComingSoon title="Batch add" /> },
          { path: "dashboard", element: <ComingSoon title="Dashboard" /> },
          { path: "displays", element: <ComingSoon title="Physical displays" /> },
          { path: "displays/:id", element: <ComingSoon title="Display" /> },
          { path: "more", element: <MorePage /> },
          { path: "artists", element: <ArtistsPage /> },
          { path: "artists/:id", element: <ArtistPage /> },
          { path: "categories", element: <TermsPage key="categories" resource="categories" /> },
          { path: "themes", element: <TermsPage key="themes" resource="themes" /> },
          { path: "locations", element: <LocationsPage /> },
          { path: "events", element: <EventsPage /> },
          { path: "settings", element: <SettingsPage /> },
          { path: "*", element: <Navigate to="/pins" replace /> },
        ],
      },
    ],
  },
]);
