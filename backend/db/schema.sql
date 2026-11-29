-- Enamel Pin Collection Manager — reference schema (PostgreSQL 13+)
-- Mirrors app/models and alembic/versions/0001_initial_schema.py.
-- Alembic is the source of truth for real databases; this file is for
-- reading, review, and quick local experiments. (Primary/foreign key
-- constraint names here are PostgreSQL defaults; Alembic uses the
-- pk_/fk_ naming convention from app/db/base.py.)

CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- ───────────────────────── Lookup tables ─────────────────────────

CREATE TABLE artists (
  id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name               VARCHAR(200) NOT NULL,
  bio                TEXT,
  profile_image_key  VARCHAR(500),
  personal_notes     TEXT,
  created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT ck_artists_name_not_blank CHECK (btrim(name) <> '')
);
CREATE UNIQUE INDEX uq_artists_name_ci   ON artists (lower(name));
CREATE INDEX        ix_artists_name_trgm ON artists USING gin (name gin_trgm_ops);

CREATE TABLE artist_links (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  artist_id   UUID NOT NULL REFERENCES artists(id) ON DELETE CASCADE,
  label       VARCHAR(50)  NOT NULL,
  url         VARCHAR(500) NOT NULL,
  sort_order  INTEGER NOT NULL DEFAULT 0,
  CONSTRAINT uq_artist_links_artist_id_url UNIQUE (artist_id, url),
  CONSTRAINT ck_artist_links_label_not_blank CHECK (btrim(label) <> '')
);
CREATE INDEX ix_artist_links_artist_id_sort_order ON artist_links (artist_id, sort_order);

CREATE TABLE categories (
  id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name         VARCHAR(100) NOT NULL,
  description  TEXT,
  created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT ck_categories_name_not_blank CHECK (btrim(name) <> '')
);
CREATE UNIQUE INDEX uq_categories_name_ci ON categories (lower(name));

CREATE TABLE themes (
  id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name         VARCHAR(100) NOT NULL,
  description  TEXT,
  created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT ck_themes_name_not_blank CHECK (btrim(name) <> '')
);
CREATE UNIQUE INDEX uq_themes_name_ci ON themes (lower(name));

CREATE TABLE locations (
  id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name         VARCHAR(200) NOT NULL,
  city         VARCHAR(100),
  region       VARCHAR(100),
  country      VARCHAR(100),          -- free text; UI defaults to "United States"
  description  TEXT,
  created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT ck_locations_name_not_blank CHECK (btrim(name) <> '')
);
CREATE INDEX ix_locations_name_trgm ON locations USING gin (name gin_trgm_ops);
CREATE INDEX ix_locations_country   ON locations (country);

CREATE TABLE events (
  id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name         VARCHAR(200) NOT NULL,
  location_id  UUID REFERENCES locations(id) ON DELETE SET NULL,
  start_date   DATE,
  end_date     DATE,
  description  TEXT,
  created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT ck_events_name_not_blank CHECK (btrim(name) <> ''),
  CONSTRAINT ck_events_valid_date_range
    CHECK (end_date IS NULL OR (start_date IS NOT NULL AND end_date >= start_date))
);
CREATE INDEX ix_events_location_id ON events (location_id);
CREATE INDEX ix_events_start_date  ON events (start_date DESC);
CREATE INDEX ix_events_name_trgm   ON events USING gin (name gin_trgm_ops);

CREATE TABLE display_locations (
  id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name         VARCHAR(200) NOT NULL,
  type         VARCHAR(50)  NOT NULL,  -- flexible free text
  room         VARCHAR(100),
  description  TEXT,
  photo_key    VARCHAR(500),
  sort_order   INTEGER NOT NULL DEFAULT 0,
  created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT ck_display_locations_name_not_blank CHECK (btrim(name) <> ''),
  CONSTRAINT ck_display_locations_type_not_blank CHECK (btrim(type) <> '')
);
CREATE UNIQUE INDEX uq_display_locations_name_ci ON display_locations (lower(name));

-- ───────────────────────── Pins ─────────────────────────

CREATE TABLE pins (
  id                       UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name                     VARCHAR(200) NOT NULL,
  description              TEXT,
  category_id              UUID REFERENCES categories(id)        ON DELETE SET NULL,
  artist_id                UUID REFERENCES artists(id)           ON DELETE SET NULL,
  acquisition_date         DATE,
  acquisition_location_id  UUID REFERENCES locations(id)         ON DELETE SET NULL,
  event_id                 UUID REFERENCES events(id)            ON DELETE SET NULL,
  display_location_id      UUID REFERENCES display_locations(id) ON DELETE SET NULL,
  personal_notes           TEXT,
  created_at               TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at               TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT ck_pins_name_not_blank CHECK (btrim(name) <> '')
);
CREATE INDEX ix_pins_category_id             ON pins (category_id);
CREATE INDEX ix_pins_artist_id               ON pins (artist_id);
CREATE INDEX ix_pins_acquisition_location_id ON pins (acquisition_location_id);
CREATE INDEX ix_pins_event_id                ON pins (event_id);
CREATE INDEX ix_pins_display_location_id     ON pins (display_location_id);
CREATE INDEX ix_pins_created_at              ON pins (created_at DESC);
CREATE INDEX ix_pins_acquisition_date        ON pins (acquisition_date);
CREATE INDEX ix_pins_name_trgm               ON pins USING gin (name gin_trgm_ops);

CREATE TABLE pin_photos (
  id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  pin_id             UUID NOT NULL REFERENCES pins(id) ON DELETE CASCADE,
  storage_key        VARCHAR(500) NOT NULL,
  original_filename  VARCHAR(255),
  content_type       VARCHAR(100) NOT NULL,
  byte_size          BIGINT NOT NULL,
  width              INTEGER,
  height             INTEGER,
  is_primary         BOOLEAN NOT NULL DEFAULT false,
  sort_order         INTEGER NOT NULL DEFAULT 0,
  created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT uq_pin_photos_storage_key UNIQUE (storage_key),
  CONSTRAINT ck_pin_photos_content_type_allowed
    CHECK (content_type IN ('image/jpeg', 'image/png', 'image/webp')),
  CONSTRAINT ck_pin_photos_byte_size_positive CHECK (byte_size > 0),
  CONSTRAINT ck_pin_photos_width_positive  CHECK (width  IS NULL OR width  > 0),
  CONSTRAINT ck_pin_photos_height_positive CHECK (height IS NULL OR height > 0)
);
CREATE INDEX        ix_pin_photos_pin_id_sort_order ON pin_photos (pin_id, sort_order);
CREATE UNIQUE INDEX uq_pin_photos_one_primary       ON pin_photos (pin_id) WHERE is_primary;

CREATE TABLE pin_themes (
  pin_id    UUID NOT NULL REFERENCES pins(id)   ON DELETE CASCADE,
  theme_id  UUID NOT NULL REFERENCES themes(id) ON DELETE CASCADE,
  PRIMARY KEY (pin_id, theme_id)
);
CREATE INDEX ix_pin_themes_theme_id ON pin_themes (theme_id);

-- ───────────────────────── Auth ─────────────────────────

CREATE TABLE users (
  id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  email          VARCHAR(255) NOT NULL,
  password_hash  VARCHAR(255) NOT NULL,   -- Argon2id
  created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX uq_users_email_ci ON users (lower(email));

CREATE TABLE sessions (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id       UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  token_hash    CHAR(64) NOT NULL,         -- SHA-256 hex of the cookie token
  user_agent    VARCHAR(500),
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  last_seen_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  expires_at    TIMESTAMPTZ NOT NULL,
  CONSTRAINT uq_sessions_token_hash UNIQUE (token_hash)
);
CREATE INDEX ix_sessions_user_id    ON sessions (user_id);
CREATE INDEX ix_sessions_expires_at ON sessions (expires_at);
