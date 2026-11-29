# Schema notes: decisions behind 0001_initial_schema

12 tables: `pins`, `pin_photos`, `artists`, `artist_links`, `categories`, `themes`,
`pin_themes`, `locations`, `events`, `display_locations`, `users`, `sessions`.

## Decisions
| Topic | Decision |
|---|---|
| Pin identity | One row = one unique, physical pin. No copies or ownership table. |
| IDs | UUID (`gen_random_uuid()`; ORM also sets `uuid4` so ids are known before flush). |
| Category | **One per pin**, optional (`pins.category_id`). Broad buckets, e.g. Animals, Anime, Travel. |
| Themes | Many per pin (`pin_themes`). Specific subjects, e.g. Foxes, Pokémon, Japan. |
| Artist | Zero or one per pin. Links go in `artist_links` (free-text label). |
| Acquisition date | Optional plain `DATE`. No precision column. |
| Location vs event | Independent and both optional. The UI pre-fills location from the event. Location reports use `COALESCE(pins.acquisition_location_id, events.location_id)`. |
| Country | Free text. The UI defaults to "United States" and autocompletes. |
| Display tracking | Current location only. `NULL` = unassigned. |
| Display type | Flexible free text. The API normalises capitalisation. |
| Photos | Optional (pins may have none). JPEG/PNG/WebP. At most one primary per pin (enforced by the DB). The app promotes a new primary when needed. Thumbnails are derived by key convention. |
| Name uniqueness | Case-insensitive unique: artists, categories, themes, display locations, user email. Pins, locations and events are **not** unique. |
| Auth | One shared account. Server-side sessions; cookie token stored only as a SHA-256 hash. |

## Delete behaviour
| Deleting… | Effect |
|---|---|
| pin | photo rows + theme links cascade. **App** deletes image files *after* commit. |
| category | `pins.category_id` → NULL |
| theme | `pin_themes` rows removed |
| artist | `pins.artist_id` → NULL; `artist_links` cascade |
| location | `pins.acquisition_location_id` → NULL; `events.location_id` → NULL. The confirm dialog shows the pins affected via events. |
| event | `pins.event_id` → NULL |
| display location | `pins.display_location_id` → NULL (pins become unassigned) |
| user | sessions cascade |

## Rules enforced in the API, not the DB
- First photo uploaded becomes primary. Deleting the primary promotes the next by `sort_order`.
- Upload: write file → insert row → delete file if the insert fails.
- Delete: commit DB → delete files. A periodic cleanup removes orphaned files.
- Acquisition date not in the future (Pydantic; a CHECK on `current_date` can break restores).
- Artist link URLs must be http(s).
- `updated_at` is maintained by SQLAlchemy `onupdate`. Raw SQL updates won't touch it.
