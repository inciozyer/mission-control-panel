"""Restricted areas (geofences) and geofence references on events.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-08
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geometry

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "geofences",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("polygon", Geometry("POLYGON", srid=4326, spatial_index=False), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_by_id", sa.String(32), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("idx_geofences_polygon", "geofences", ["polygon"], postgresql_using="gist")
    op.add_column("events", sa.Column("geofence_id", sa.String(32), nullable=True))


def downgrade() -> None:
    op.drop_column("events", "geofence_id")
    op.drop_index("idx_geofences_polygon", table_name="geofences")
    op.drop_table("geofences")
