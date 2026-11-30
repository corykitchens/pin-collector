/**
 * API types, mirroring the backend's Pydantic schemas (backend/app/schemas).
 * Keep in sync with the OpenAPI spec at /api/openapi.json.
 */

export type UUID = string;
export type ISODate = string; // "2026-11-29"
export type ISODateTime = string;

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface ErrorBody {
  detail: string;
  code: string;
  fields: Record<string, string>;
  existing?: { id: UUID; name?: string };
  retry_after?: number;
}

export interface Ref {
  id: UUID;
  name: string;
}
export interface LocationRef extends Ref {
  city: string | null;
  country: string | null;
}
export interface EventRef extends Ref {
  start_date: ISODate | null;
  location: LocationRef | null;
}
export interface DisplayRef extends Ref {
  room: string | null;
}

export interface Photo {
  id: UUID;
  thumb_url: string;
  medium_url: string;
  original_url: string;
  is_primary: boolean;
  sort_order: number;
  width: number | null;
  height: number | null;
}

export interface PinSummary {
  id: UUID;
  name: string;
  artist: Ref | null;
  category: Ref | null;
  themes: Ref[];
  primary_photo: Photo | null;
  acquisition_date: ISODate | null;
  created_at: ISODateTime;
}

export interface PinDetail extends PinSummary {
  description: string | null;
  personal_notes: string | null;
  acquisition_location: LocationRef | null;
  event: EventRef | null;
  display_location: DisplayRef | null;
  photos: Photo[];
  updated_at: ISODateTime;
}

export interface PinWrite {
  id?: UUID;
  name: string;
  description?: string | null;
  category_id?: UUID | null;
  artist_id?: UUID | null;
  theme_ids?: UUID[];
  acquisition_date?: ISODate | null;
  acquisition_location_id?: UUID | null;
  event_id?: UUID | null;
  display_location_id?: UUID | null;
  personal_notes?: string | null;
}

export type PinSort = "recent" | "acquired" | "name" | "artist" | "category" | "relevance";

export interface PinFilters {
  q?: string;
  category_id?: UUID[];
  theme_id?: UUID[];
  theme_match?: "any" | "all";
  artist_id?: UUID[];
  location_id?: UUID[];
  event_id?: UUID[];
  display_id?: UUID[];
  unassigned?: boolean;
  no_artist?: boolean;
  no_category?: boolean;
  needs_photo?: boolean;
  sort?: PinSort;
}

// ---------- lookups ----------

export interface Term {
  id: UUID;
  name: string;
  description: string | null;
  pin_count: number;
}

export interface ArtistSummary {
  id: UUID;
  name: string;
  profile_image_url: string | null;
  pin_count: number;
}

export interface ArtistLink {
  id: UUID;
  label: string;
  url: string;
  sort_order: number;
}

export interface ArtistDetail extends ArtistSummary {
  bio: string | null;
  personal_notes: string | null;
  links: ArtistLink[];
  created_at: string;
  updated_at: string;
}

export type MergeOut<T> = T & { moved_pins: number };

export interface Location {
  id: UUID;
  name: string;
  city: string | null;
  region: string | null;
  country: string | null;
  description: string | null;
  pin_count: number;
  event_count: number;
}

export interface Event {
  id: UUID;
  name: string;
  start_date: ISODate | null;
  end_date: ISODate | null;
  description: string | null;
  location: LocationRef | null;
  pin_count: number;
}

export interface Display {
  id: UUID;
  name: string;
  type: string;
  room: string | null;
  description: string | null;
  photo_url: string | null;
  sort_order: number;
  pin_count: number;
}

export interface DisplayList {
  items: Display[];
  unassigned_count: number;
}

export interface UsageOut {
  pins: number;
  events: number | null;
  indirect_pins: number | null;
  links: number | null;
}

export interface Me {
  email: string;
}

/** Resources that share the lookup pattern (requirements 12.6). */
export type LookupResource = "artists" | "categories" | "themes" | "locations" | "events" | "displays";

// ---------- data operations ----------

export interface StorageUsage {
  total_bytes: number;
  object_count: number;
  pin_photo_count: number;
}

export interface RestoreOut {
  counts: Record<string, number>;
  files_written: number;
  files_already_present: number;
  files_removed: number;
  missing_media: number;
}

export interface DeleteCollectionOut {
  pins_deleted: number;
  files_deleted: number;
}
