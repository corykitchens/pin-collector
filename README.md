# Pin Collector

Shared enamel pin collection manager: one repository, one container in production.

- **Requirements (source of truth):** `Enamel Pin Collection Manager - Requirements v4.2.docx`
- **Schema decisions:** `backend/SCHEMA_NOTES.md`
- **API docs (when running):** http://localhost:8000/api/docs

```
pin-collector/
├── backend/            FastAPI app, SQLAlchemy models, Alembic, tests
├── frontend/           React + Vite + TypeScript, Tailwind v4, TanStack Query, React Router
├── Dockerfile          production image: builds the frontend, serves it + /api from FastAPI
├── docker-compose.yml  local development: db, api, web, test, migrate
└── render.yaml         Render Blueprint (web service + Render Postgres; images in Cloudflare R2)
```

## Local development

```bash
docker compose up --build                 # db + api (:8000) + web (:5173)
docker compose exec api python -m app.cli create-user --email you@example.com
```
Open http://localhost:5173. The Vite dev server forwards `/api` to FastAPI, so the browser
sees one origin, just like production. Images are stored in a Docker volume (`STORAGE_BACKEND=local`).

Calling the API by hand (e.g. from `/api/docs`): state-changing requests need the header
`X-Requested-With: pin-collector`, and everything except `/api/health` and `/api/auth/login`
needs the session cookie from logging in.

## Frontend

```bash
cd frontend
npm install            # then commit package-lock.json so Render builds are reproducible
npm run typecheck      # strict TypeScript
npm test               # unit tests (filters, image resize helpers)
```
`docker compose up` runs the Vite dev server for you; these commands are for editor/CI use.

Built so far (stage 3, steps 1–3):
- Sign-in, session handling, bottom navigation (phones) / sidebar (desktop), installable on the home screen
- Collection gallery: pinned search, quick category chips, filter drawer (themes any/all, artist, location,
  event, display, tidy-up filters), removable chips, sort, cards / compact grid, infinite scroll; filters live in the URL
- Pin Details: photos, details, Edit, Move to display, Delete
- Add / Edit pin: photos resized in the browser (2560 px, rotation applied, metadata stripped), search-or-create
  pickers, event pre-fills location and date, similar-name hint, "Save & add another" keeps the event/location/date/display
- Settings: theme, gallery layout, default sort (per device), sign out

API types live in `frontend/src/api/types.ts`, written to mirror the backend schemas.

## Tests

```bash
docker compose run --rm --build test      # pytest against PostgreSQL (database pins_test)
docker compose run --rm migrate           # stage 1 migration check
```

## Deploying to Render + Cloudflare R2

1. **R2:** create a bucket (e.g. `pin-collector`) and an R2 API token with read/write access
   to it. Note the account's S3 endpoint `https://<account_id>.r2.cloudflarestorage.com`.
2. **Render:** *New → Blueprint*, point it at this repository. `render.yaml` creates the
   web service (Starter, Docker) and a Render Postgres 16 database, and wires `DATABASE_URL`.
3. Fill in the prompted values: `PUBLIC_ORIGIN` (your Render URL or custom domain, no trailing
   slash), `S3_BUCKET`, `S3_ENDPOINT_URL`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`.
4. Deploy. The container runs `alembic upgrade head`, then uvicorn on `$PORT`.
5. Create the shared account from the service's **Shell** tab:
   `python -m app.cli create-user --email you@example.com`
6. Before relying on backup/restore, test a large upload: request-size behaviour of
   Render's proxy should be verified.

Plan names in `render.yaml` follow Render's Blueprint spec at the time of writing; check
https://render.com/docs/blueprint-spec and current pricing before the first deploy.

## Bulk import (seed spreadsheet + photos)

`python -m app.cli import-workbook <file.xlsx> --photos <folder>` reads the seed workbook
(tabs: Pins, Categories, Themes, Artists, Locations, Events) and uploads each pin's photos
through the same pipeline as the app (orientation fix, GPS strip, 2560 px cap, thumbnails).

* **Dry run by default.** It validates the sheet, finds every photo, then runs the whole
  database import in a transaction and rolls it back, printing exactly what would change.
  `--commit` does it for real (asks for `yes`; `--yes` skips the prompt).
* **All or nothing.** Any failure rolls the database back and deletes the files it uploaded.
* **Safe to re-run.** Pins keep a stable id derived from their first photo's file name, and
  everything else matches by name (case-insensitive). Filled-in cells update the app; empty
  cells leave existing values alone; a filled themes cell replaces the pin's themes; photos
  already imported are skipped. So: import now, fill in artist/event/location columns later,
  run it again.
* `photos` holds one or more file names separated by `;`; `.jpg` is assumed when there's no
  extension; matching is case-insensitive and searches subfolders. The first photo is primary.
* Categories and themes that no pin uses are skipped (they're usually renamed leftovers);
  `--include-unused` keeps them. `--no-photos` imports data only. `--sheet` picks another tab.
* Warnings (year-only dates, near-duplicate themes, unknown categories…) don't block the import.
  Errors do: missing photo files, unreadable images, pins without names, a photo used twice.

**1. Rehearse locally.** Put the files in `backend/import/` (git-ignored):

    backend/import/seed.xlsx
    backend/import/photos/20261129_143913.jpg …

    docker compose up -d --build db api
    docker compose run --rm api python -m app.cli import-workbook import/seed.xlsx --photos import/photos
    docker compose run --rm api python -m app.cli import-workbook import/seed.xlsx --photos import/photos --commit

Check the result at http://localhost:5173. `docker compose down -v` wipes it to try again.

**2. Import into production.** Copy `backend/import.env.example` to `backend/import.env`
and fill in the Render *External Database URL* and the R2 settings, then:

    docker compose run --rm import-prod import/seed.xlsx --photos import/photos
    docker compose run --rm import-prod import/seed.xlsx --photos import/photos --commit

The dry run prints the target database host and bucket. Check them before committing.

## Backups

**From the app:** Settings → Data → *Download a backup* gives one `.zip` with every record and
every image (originals and thumbnails). *Restore* replaces the whole collection with a backup
(type REPLACE); the account and sign-ins are kept. The gallery's download button exports the
current filtered view as CSV.

**From your computer (no browser size limits; good for a regular copy):**

    docker compose run --rm prod-cli backup                 # -> backend/backups/pin-collection-<date>.zip
    docker compose run --rm prod-cli restore backups/pin-collection-<date>.zip

`prod-cli` uses the same `backend/import.env` as `import-prod`. Against your local stack use
`docker compose run --rm api python -m app.cli backup` instead.

How a restore stays safe: the archive is fully validated first (manifest, schema revision, file
paths, sizes, every row); images the storage lacks are uploaded; all collection tables are
replaced in one transaction; only then are images the restored data no longer uses deleted. If
anything fails, the database is unchanged and the newly uploaded images are removed. A backup
can only be restored by an app at the same schema revision.

## API implementation status

| Area | Status |
|---|---|
| Auth: login, logout, me, change password, sessions, rate limiting, CSRF | ✅ Implemented |
| Pins: gallery query (search, filters, theme any/all, sorting, paging), CRUD, idempotent create, similar names | ✅ Implemented |
| Photos: upload pipeline, primary, order, delete; `/api/media` serving | ✅ Implemented |
| Categories, themes, artists (+ links), locations (+ countries), events, displays (+ order, types): CRUD + `/usage` | ✅ Implemented |
| Stats: summary, distribution | ✅ Implemented |
| Storage usage | ✅ Implemented |
| CLI: create-user, reset-password, revoke-sessions | ✅ Implemented |
| Batch add, bulk update | ⏳ Stub (501) |
| Merge (categories, themes, artists) | ✅ Implemented |
| Artist avatar / display photo upload | ⏳ Stub (501) |
| Search suggestions | ⏳ Stub (501) |
| CSV export, backup, restore, delete collection (+ Settings → Data screen, CLI backup/restore) | ✅ Implemented |
| CLI import-workbook (seed spreadsheet + photos) | ✅ Implemented |

Stubs are real routes with their final request/response schemas, so the OpenAPI spec (and the
TypeScript types generated from it in stage 3) are already complete.
