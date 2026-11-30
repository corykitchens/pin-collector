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
| Merge (categories, themes, artists) | ⏳ Stub (501) |
| Artist avatar / display photo upload | ⏳ Stub (501) |
| Search suggestions | ⏳ Stub (501) |
| CSV export, backup, restore, delete collection | ⏳ Stub (501) |
| CLI import-csv | ⏳ Stub |

Stubs are real routes with their final request/response schemas, so the OpenAPI spec (and the
TypeScript types generated from it in stage 3) are already complete.
