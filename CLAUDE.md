# Pin Collector — guide for Claude Code

A web app for managing one enamel pin collection (~250 pins). One shared login
for two people, mobile-first, installable as a PWA. Live at https://pin-collector-3a5f.onrender.com/.
Source of truth for requirements: `Enamel Pin Collection Manager - Requirements v4.2.docx`,
with one later decision overriding it: **physical displays are out of scope** (removed in
migration 0002). Track only the collection and its entities, never where a pin is displayed.

## Stack and layout

One repo, one container: FastAPI serves `/api` and the built SPA from `static/` on the same origin.

- `backend/` — Python 3.12, FastAPI, SQLAlchemy 2.0 (typed `Mapped[]`), Alembic, Pydantic v2,
  pydantic-settings, psycopg 3, PostgreSQL 16 + pg_trgm, Pillow, argon2-cffi, boto3, openpyxl.
  - `app/models/` ORM · `app/schemas/` request/response models · `app/services/` logic ·
    `app/api/routes/` thin routes · `app/cli.py` admin commands · `alembic/versions/` migrations
- `frontend/` — React 19 + TypeScript + Vite 6, Tailwind v4 (`@tailwindcss/vite`, CSS-variable
  theme, `.dark`), TanStack Query v5, React Router v7 (import from `"react-router"`),
  react-hook-form + zod, lucide-react, cva/clsx/tailwind-merge.
  - `src/api/` (`types.ts` hand-mirrors backend schemas; `http.ts`; `queries.ts` hooks) ·
    `src/components/` · `src/features/<area>/` · `src/lib/`
- Hosting: Render (Docker web service, Starter) + Render Postgres (`render.yaml`); images in
  Cloudflare R2 (S3 API, region `auto`). Secrets only in the Render dashboard (`sync: false`).

## Commands

```
docker compose up --build                 # db + api :8000 + web :5173 (open http://localhost:5173)
docker compose run --rm --build test      # backend tests (database pins_test)
docker compose run --rm migrate           # migration check
cd frontend && npm install && npm run typecheck && npm test && npm run build
docker compose exec api python -m app.cli create-user --email you@example.com
docker compose run --rm api python -m app.cli import-workbook import/seed.xlsx --photos import/photos [--commit]
docker compose run --rm prod-cli backup   # PRODUCTION; settings from backend/import.env (git-ignored)
```

Always run the backend tests and the frontend typecheck after changes. The production image
builds the frontend with `npx vite build` (no type check), so type errors must be caught locally.

## Conventions (keep these)

- **API errors:** `APIError(status, code, detail, fields=None, **extra)` → JSON
  `{detail, code, fields, ...}`. Lookup name clash → `409 name_taken` with the `existing` record.
- **Auth:** server-side sessions. The cookie holds a token; only its SHA-256 is stored. Cookie
  `__Host-pin_session` in prod, `pin_session` in dev. 30-day sliding expiry. CSRF: unsafe methods
  need header `X-Requested-With: pin-collector`, and Origin must equal `PUBLIC_ORIGIN`. Login
  rate limit: 5 failures / 15 min per IP and per email.
- **IDs:** UUID primary keys. Pins accept a client-generated `id` (idempotent create).
- **PATCH:** use `model_fields_set` / `exclude_unset`; an explicit `null` clears a field.
- **Data rules:** one category per pin; many themes; zero-or-one artist (can be a brand);
  `acquisition_date` is a plain date (month-only → 1st of month); every lookup FK is
  `ON DELETE SET NULL`; lookup names unique case-insensitively.
- **Images:** `services/images.process_image` (verify, EXIF rotate, strip GPS, cap 2560px, WebP
  `thumb` 400 + `medium` 1200). Keys `pins/{pin_id}/{photo_id}/original.<ext>|thumb.webp|medium.webp`,
  served via `/api/media/...`. The browser resizes before upload. Storage = `services/storage`
  (`LocalStorage` in dev/tests, `S3Storage` for R2).
- **Routes that do I/O-heavy work are sync `def`** (they run in the threadpool).
- **Frontend:** server state only via TanStack Query hooks in `api/queries.ts`; uploads via the
  XHR `upload()` helper (progress); dialogs use the native `<dialog>` wrapper in
  `components/ui/dialog.tsx`; destructive confirmations require typing a word.
- Gallery filters live in the URL (`features/pins/filters.ts`); layout/sort/theme are
  per-device preferences in localStorage (no settings table).

## Status

Done: schema + migrations; auth; pins CRUD + gallery search/filters/sort; photos; all lookup
CRUD + usage; stats endpoints; storage usage; workbook import CLI (re-runnable); CSV export
(all or filtered); backup (streamed zip), restore (validated, all-or-nothing, schema-revision
locked), delete collection, plus Settings → Data screen and `backup`/`restore` CLI;
merge for categories/themes/artists (`services/merge.py`); bulk update + `GET /pins/ids`.
Frontend: login, app shell, gallery, pin detail, add/edit pin with photos, settings + data,
management screens (`features/manage/`): categories & themes (shared `TermsPage`), artist
directory + profile (links editor, pins grid), locations, events; each with search, sort,
create/edit, delete (usage counts) and, where allowed, merge; gallery selection mode with
bulk edit (`features/pins/bulk-edit.tsx`).
Real data (182 pins with photos) is in production.

Still stubbed (`501`) or missing, in the agreed order:
1. Data cleanup in the app (no code): merge duplicate themes (Charzard/Charizard, Cat/Cats,
   Flower/Flowers, lowercase variants) and Brands into Brands & Logos.
2. Dashboard screen (stats API exists), account settings (change password, signed-in
   devices; API exists), mobile/PWA polish.
3. Batch add (may be cut). v1.1: search suggestions (`/search/suggest`), artist avatars.

## Gotchas

- Render's `DATABASE_URL` is `postgres://…`; Settings normalises it to `postgresql+psycopg://`
  and `alembic/env.py` uses the normalised URL.
- Never commit `backend/import.env`, `backend/import/` (seed photos) or `backend/backups/`.
- Backups restore into the same Alembic revision, or an older one listed in
  `data_ops.LEGACY_REVISIONS` with what to drop. A migration that changes collection tables
  must add an entry there (or a real conversion) so existing backups stay restorable.
- Test media lives in one temp folder for the whole session; tests that count stored files
  call `get_storage().wipe()` first.
