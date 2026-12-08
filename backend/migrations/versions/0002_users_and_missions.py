"""Users, missions and mission references on events.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-08
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geometry

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("username", sa.String(32), nullable=False, unique=True),
        sa.Column("display_name", sa.String(64), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "missions",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("asset_track_id", sa.String(64), nullable=True),
        sa.Column("route", Geometry("LINESTRING", srid=4326, spatial_index=False), nullable=False),
        sa.Column("zone", Geometry("POLYGON", srid=4326, spatial_index=False), nullable=True),
        sa.Column("created_by_id", sa.String(32), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("reviewed_by_id", sa.String(32), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_missions_status", "missions", ["status"])

    op.add_column("events", sa.Column("mission_id", sa.String(32), nullable=True))
    op.create_index("ix_events_mission_id", "events", ["mission_id"])


def downgrade() -> None:
    op.drop_index("ix_events_mission_id", table_name="events")
    op.drop_column("events", "mission_id")
    op.drop_table("missions")
    op.drop_table("users")
