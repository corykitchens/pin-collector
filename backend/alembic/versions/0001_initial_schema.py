"""Initial schema: pins, photos, artists, taxonomy, places, displays, auth.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-11-25
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = postgresql.UUID(as_uuid=True)
TSTZ = sa.DateTime(timezone=True)


def _id() -> sa.Column:
    return sa.Column("id", UUID, server_default=sa.text("gen_random_uuid()"), nullable=False)


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column("created_at", TSTZ, server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", TSTZ, server_default=sa.func.now(), nullable=False),
    ]


def _not_blank(table: str, column: str = "name") -> sa.CheckConstraint:
    return sa.CheckConstraint(
        f"btrim({column}) <> ''", name=op.f(f"ck_{table}_{column}_not_blank")
    )


def _trgm_index(name: str, table: str, column: str = "name") -> None:
    op.create_index(
        name,
        table,
        [column],
        postgresql_using="gin",
        postgresql_ops={column: "gin_trgm_ops"},
    )


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")

    # ── artists ──────────────────────────────────────────────
    op.create_table(
        "artists",
        _id(),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("bio", sa.Text()),
        sa.Column("profile_image_key", sa.String(500)),
        sa.Column("personal_notes", sa.Text()),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_artists")),
        _not_blank("artists"),
    )
    op.create_index("uq_artists_name_ci", "artists", [sa.text("lower(name)")], unique=True)
    _trgm_index("ix_artists_name_trgm", "artists")

    op.create_table(
        "artist_links",
        _id(),
        sa.Column("artist_id", UUID, nullable=False),
        sa.Column("label", sa.String(50), nullable=False),
        sa.Column("url", sa.String(500), nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_artist_links")),
        sa.ForeignKeyConstraint(
            ["artist_id"], ["artists.id"],
            name=op.f("fk_artist_links_artist_id_artists"), ondelete="CASCADE",
        ),
        sa.UniqueConstraint("artist_id", "url", name="uq_artist_links_artist_id_url"),
        _not_blank("artist_links", "label"),
    )
    op.create_index(
        "ix_artist_links_artist_id_sort_order", "artist_links", ["artist_id", "sort_order"]
    )

    # ── categories / themes ──────────────────────────────────
    for table in ("categories", "themes"):
        op.create_table(
            table,
            _id(),
            sa.Column("name", sa.String(100), nullable=False),
            sa.Column("description", sa.Text()),
            *_timestamps(),
            sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{table}")),
            _not_blank(table),
        )
        op.create_index(f"uq_{table}_name_ci", table, [sa.text("lower(name)")], unique=True)

    # ── locations / events ───────────────────────────────────
    op.create_table(
        "locations",
        _id(),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("city", sa.String(100)),
        sa.Column("region", sa.String(100)),
        sa.Column("country", sa.String(100)),
        sa.Column("description", sa.Text()),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_locations")),
        _not_blank("locations"),
    )
    _trgm_index("ix_locations_name_trgm", "locations")
    op.create_index("ix_locations_country", "locations", ["country"])

    op.create_table(
        "events",
        _id(),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("location_id", UUID),
        sa.Column("start_date", sa.Date()),
        sa.Column("end_date", sa.Date()),
        sa.Column("description", sa.Text()),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_events")),
        sa.ForeignKeyConstraint(
            ["location_id"], ["locations.id"],
            name=op.f("fk_events_location_id_locations"), ondelete="SET NULL",
        ),
        _not_blank("events"),
        sa.CheckConstraint(
            "end_date IS NULL OR (start_date IS NOT NULL AND end_date >= start_date)",
            name=op.f("ck_events_valid_date_range"),
        ),
    )
    op.create_index(op.f("ix_events_location_id"), "events", ["location_id"])
    op.create_index("ix_events_start_date", "events", [sa.text("start_date DESC")])
    _trgm_index("ix_events_name_trgm", "events")

    # ── display_locations ────────────────────────────────────
    op.create_table(
        "display_locations",
        _id(),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("type", sa.String(50), nullable=False),
        sa.Column("room", sa.String(100)),
        sa.Column("description", sa.Text()),
        sa.Column("photo_key", sa.String(500)),
        sa.Column("sort_order", sa.Integer(), server_default=sa.text("0"), nullable=False),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_display_locations")),
        _not_blank("display_locations"),
        _not_blank("display_locations", "type"),
    )
    op.create_index(
        "uq_display_locations_name_ci", "display_locations", [sa.text("lower(name)")], unique=True
    )

    # ── pins ─────────────────────────────────────────────────
    fks = {
        "category_id": ("categories", "SET NULL"),
        "artist_id": ("artists", "SET NULL"),
        "acquisition_location_id": ("locations", "SET NULL"),
        "event_id": ("events", "SET NULL"),
        "display_location_id": ("display_locations", "SET NULL"),
    }
    op.create_table(
        "pins",
        _id(),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("category_id", UUID),
        sa.Column("artist_id", UUID),
        sa.Column("acquisition_date", sa.Date()),
        sa.Column("acquisition_location_id", UUID),
        sa.Column("event_id", UUID),
        sa.Column("display_location_id", UUID),
        sa.Column("personal_notes", sa.Text()),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pins")),
        *[
            sa.ForeignKeyConstraint(
                [col], [f"{ref}.id"],
                name=op.f(f"fk_pins_{col}_{ref}"), ondelete=on_delete,
            )
            for col, (ref, on_delete) in fks.items()
        ],
        _not_blank("pins"),
    )
    for col in fks:
        op.create_index(op.f(f"ix_pins_{col}"), "pins", [col])
    op.create_index("ix_pins_created_at", "pins", [sa.text("created_at DESC")])
    op.create_index("ix_pins_acquisition_date", "pins", ["acquisition_date"])
    _trgm_index("ix_pins_name_trgm", "pins")

    op.create_table(
        "pin_photos",
        _id(),
        sa.Column("pin_id", UUID, nullable=False),
        sa.Column("storage_key", sa.String(500), nullable=False),
        sa.Column("original_filename", sa.String(255)),
        sa.Column("content_type", sa.String(100), nullable=False),
        sa.Column("byte_size", sa.BigInteger(), nullable=False),
        sa.Column("width", sa.Integer()),
        sa.Column("height", sa.Integer()),
        sa.Column("is_primary", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("created_at", TSTZ, server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pin_photos")),
        sa.ForeignKeyConstraint(
            ["pin_id"], ["pins.id"], name=op.f("fk_pin_photos_pin_id_pins"), ondelete="CASCADE"
        ),
        sa.UniqueConstraint("storage_key", name=op.f("uq_pin_photos_storage_key")),
        sa.CheckConstraint(
            "content_type IN ('image/jpeg', 'image/png', 'image/webp')",
            name=op.f("ck_pin_photos_content_type_allowed"),
        ),
        sa.CheckConstraint("byte_size > 0", name=op.f("ck_pin_photos_byte_size_positive")),
        sa.CheckConstraint("width IS NULL OR width > 0", name=op.f("ck_pin_photos_width_positive")),
        sa.CheckConstraint(
            "height IS NULL OR height > 0", name=op.f("ck_pin_photos_height_positive")
        ),
    )
    op.create_index("ix_pin_photos_pin_id_sort_order", "pin_photos", ["pin_id", "sort_order"])
    op.create_index(
        "uq_pin_photos_one_primary",
        "pin_photos",
        ["pin_id"],
        unique=True,
        postgresql_where=sa.text("is_primary"),
    )

    op.create_table(
        "pin_themes",
        sa.Column("pin_id", UUID, nullable=False),
        sa.Column("theme_id", UUID, nullable=False),
        sa.PrimaryKeyConstraint("pin_id", "theme_id", name=op.f("pk_pin_themes")),
        sa.ForeignKeyConstraint(
            ["pin_id"], ["pins.id"], name=op.f("fk_pin_themes_pin_id_pins"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["theme_id"], ["themes.id"],
            name=op.f("fk_pin_themes_theme_id_themes"), ondelete="CASCADE",
        ),
    )
    op.create_index(op.f("ix_pin_themes_theme_id"), "pin_themes", ["theme_id"])

    # ── auth ─────────────────────────────────────────────────
    op.create_table(
        "users",
        _id(),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
    )
    op.create_index("uq_users_email_ci", "users", [sa.text("lower(email)")], unique=True)

    op.create_table(
        "sessions",
        _id(),
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("token_hash", sa.CHAR(64), nullable=False),
        sa.Column("user_agent", sa.String(500)),
        sa.Column("created_at", TSTZ, server_default=sa.func.now(), nullable=False),
        sa.Column("last_seen_at", TSTZ, server_default=sa.func.now(), nullable=False),
        sa.Column("expires_at", TSTZ, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sessions")),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_sessions_user_id_users"), ondelete="CASCADE"
        ),
        sa.UniqueConstraint("token_hash", name=op.f("uq_sessions_token_hash")),
    )
    op.create_index(op.f("ix_sessions_user_id"), "sessions", ["user_id"])
    op.create_index("ix_sessions_expires_at", "sessions", ["expires_at"])


def downgrade() -> None:
    # Reverse dependency order. pg_trgm is left installed (harmless, may be shared).
    for table in (
        "sessions",
        "users",
        "pin_themes",
        "pin_photos",
        "pins",
        "display_locations",
        "events",
        "locations",
        "themes",
        "categories",
        "artist_links",
        "artists",
    ):
        op.drop_table(table)
