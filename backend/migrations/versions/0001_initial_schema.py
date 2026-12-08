"""Initial schema: tracks, track positions and events.

Revision ID: 0001
Revises:
Create Date: 2026-12-08
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geometry

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def point(nullable: bool = False) -> sa.Column:
    # Spatial indexes are created explicitly below so the migration is the single source.
    return sa.Column("geom", Geometry("POINT", srid=4326, spatial_index=False), nullable=nullable)


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")

    op.create_table(
        "tracks",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("affiliation", sa.String(16), nullable=False),
        sa.Column("callsign", sa.String(32), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("source", sa.String(32), nullable=False),
        point(),
        sa.Column("alt_m", sa.Float(), nullable=False),
        sa.Column("heading_deg", sa.Float(), nullable=False),
        sa.Column("speed_mps", sa.Float(), nullable=False),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("idx_tracks_geom", "tracks", ["geom"], postgresql_using="gist")

    op.create_table(
        "track_positions",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "track_id",
            sa.String(64),
            sa.ForeignKey("tracks.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
        point(),
        sa.Column("alt_m", sa.Float(), nullable=False),
        sa.Column("heading_deg", sa.Float(), nullable=False),
        sa.Column("speed_mps", sa.Float(), nullable=False),
    )
    op.create_index(
        "idx_track_positions_geom", "track_positions", ["geom"], postgresql_using="gist"
    )
    op.create_index("ix_track_positions_track_id_ts", "track_positions", ["track_id", "ts"])

    op.create_table(
        "events",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("type", sa.String(32), nullable=False),
        sa.Column("severity", sa.String(16), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("track_id", sa.String(64), nullable=True),
        sa.Column("related_track_id", sa.String(64), nullable=True),
        point(nullable=True),
    )
    op.create_index("ix_events_ts", "events", ["ts"])
    op.create_index("ix_events_type", "events", ["type"])
    op.create_index("ix_events_track_id", "events", ["track_id"])


def downgrade() -> None:
    op.drop_table("events")
    op.drop_table("track_positions")
    op.drop_table("tracks")
