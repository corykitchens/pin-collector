"""Remove physical displays: pins.display_location_id and the display_locations table.

Displays were dropped from the requirements (only the collection itself is tracked).
Any display assignments are discarded; pins are not affected otherwise.

Revision ID: 0002_remove_displays
Revises: 0001_initial_schema
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_remove_displays"
down_revision: str | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_index(op.f("ix_pins_display_location_id"), table_name="pins")
    op.drop_constraint(op.f("fk_pins_display_location_id_display_locations"), "pins", type_="foreignkey")
    op.drop_column("pins", "display_location_id")
    op.drop_table("display_locations")  # its unique name index goes with it


def downgrade() -> None:
    """Recreates the empty structure only; assignments removed by upgrade are not restored."""
    op.create_table(
        "display_locations",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("type", sa.String(50), nullable=False),
        sa.Column("room", sa.String(100)),
        sa.Column("description", sa.Text()),
        sa.Column("photo_key", sa.String(500)),
        sa.Column("sort_order", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_display_locations")),
        sa.CheckConstraint("btrim(name) <> ''", name=op.f("ck_display_locations_name_not_blank")),
        sa.CheckConstraint("btrim(type) <> ''", name=op.f("ck_display_locations_type_not_blank")),
    )
    op.create_index("uq_display_locations_name_ci", "display_locations", [sa.text("lower(name)")], unique=True)
    op.add_column("pins", sa.Column("display_location_id", postgresql.UUID(as_uuid=True)))
    op.create_foreign_key(
        op.f("fk_pins_display_location_id_display_locations"), "pins", "display_locations",
        ["display_location_id"], ["id"], ondelete="SET NULL",
    )
    op.create_index(op.f("ix_pins_display_location_id"), "pins", ["display_location_id"])
