# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

Enamel pin collection manager for one shared account. FastAPI + SQLAlchemy 2 + PostgreSQL 16 backend, React + Vite + TypeScript frontend (still a placeholder: `frontend/src/main.tsx` only). In production a single container serves both on one origin (Render, images in Cloudflare R2).

- **Requirements (source of truth):** `Enamel Pin Collection Manager - Requirements v4.2.docx`
- **Schema decisions and delete behaviour:** `backend/SCHEMA_NOTES.md`. Read it before touching models, deletes or photo handling.
- `backend/db/schema.sql` is a reference copy for reading only. Alembic is authoritative.

## Commands

Everything runs through Docker Compose from the repo root:

```bash
docker compose up --build                       # db + api (:8000, --reload) + web (:5173)
docker compose exec api python -m app.cli create-user --email you@example.com
docker compose run --rm --build test            # full pytest suite against database pins_test
docker compose run --rm test pytest tests/test_pins.py::test_name -q   # single test
docker compose run --rm migrate                 # upgrade → 12 tables → alembic check → downgrade → upgrade
docker compose exec api alembic revision --autogenerate -m "describe change"
docker compose down -v                          # also DELETES the dev database
```

Frontend: `npm run build` runs `tsc --noEmit` then `vite build`. `npm run gen:api` regenerates `src/api/schema.d.ts` from the running API's OpenAPI spec.

To run the backend outside Docker, copy `.env.example` to `backend/.env`.

## Architecture

**App wiring (`backend/app/main.py`).** Every route lives under `/api`. `health` and `auth` are public. All other routers are mounted on a `protected` router with `csrf_protect` and `require_session` dependencies, so new routers go in that list and get auth for free. An unmatched `/api/*` path returns JSON 404. If `static/index.html` exists (production image), FastAPI also serves the SPA with an index.html fallback. In dev, Vite proxies `/api` to the API instead.

**Auth/CSRF (`app/api/deps.py`, `app/core/security.py`).** Sessions are stored server-side, and the cookie token is kept only as a SHA-256 hash. Expiry slides, written at most once per `session_touch_minutes`. Non-GET requests must send `X-Requested-With: pin-collector`, and the Origin header, if present, must equal `PUBLIC_ORIGIN`. The cookie is named `__Host-pin_session` in production and `pin_session` elsewhere.

**Errors (`app/core/errors.py`).** Every error response has the shape `{detail, code, fields, ...extra}`. Raise `APIError(status, code, detail, fields=...)` or use the helpers `not_found()` and `invalid_field()`, never `HTTPException`. Validation errors are flattened into `fields` keyed by field name.

**Layers.** `routes/` holds thin handlers. `services/` holds the query logic (`pins.py` covers gallery filters, sorting and trigram similar names; `lookups.py` covers name uniqueness and patch helpers). `serializers.py` builds the response schemas from ORM objects. `schemas/` holds Pydantic I/O models. Categories and themes share one router factory in `routes/terms.py`. Locations and events live together in `routes/places.py`.

**Storage (`app/services/storage.py`).** A `Storage` protocol with `LocalStorage` (dev/test) and S3 (R2) backends, chosen by `STORAGE_BACKEND`. Keys are built from IDs only (`pins/{pin_id}/{photo_id}/original.jpg`) and must start with `pins/`, `artists/` or `displays/`. Thumbnails are found by key convention, not by DB columns. Media is served through the authenticated `/api/media` route.

**Images (`app/services/images.py`).** The pipeline verifies each upload, fixes orientation, strips GPS data and builds 400px and 1200px derivatives. The browser is expected to pre-resize, so clean uploads are stored byte-for-byte.

**Invariants the app enforces (not the DB).** See SCHEMA_NOTES for the full list:
- The first photo becomes primary. Deleting the primary promotes the next one by `sort_order`.
- Upload order: write file, insert row, delete the file if the insert fails. Delete order: commit the DB, then delete files.
- `updated_at` relies on SQLAlchemy `onupdate`, so raw SQL updates will not bump it.
- Acquisition dates may not be in the future. Validate this in Pydantic, not with a DB CHECK.

**Schema changes.** Tests build tables with `Base.metadata.create_all`, not migrations, so a passing test suite does not prove a migration is right. After changing models, write an Alembic revision and run `docker compose run --rm migrate`. Its `alembic check` step catches drift between models and migrations. It also asserts exactly 12 tables, so update that count in `backend/scripts/validate_migrations.sh` when you add a table. Constraint names follow the `pk_`/`fk_` naming convention defined in `app/db/base.py`. The schema needs the `pg_trgm` extension.

**Stubs.** Batch add, bulk update, merges, artist and display photo upload, search suggestions, CSV export, backup/restore and delete collection are real routes that return 501 (`not_implemented`), but their request and response schemas are already final. Implement them in place and keep those schemas. Without that, the generated OpenAPI/TypeScript types would change. The README status table tracks what is done.

## Tests

`backend/tests/conftest.py` creates `pins_test` if it is missing, uses a temporary `MEDIA_ROOT`, and truncates every table and clears the login rate limiter after each test. Fixtures:
- `anon` is an unauthenticated TestClient with the CSRF header set.
- `client` is the same client, logged in.
- `make` provides factories such as `make.pin()` and `make.theme()`.
- `jpeg_bytes()` generates upload data.
