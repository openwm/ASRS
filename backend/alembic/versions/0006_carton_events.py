"""carton lifecycle audit log

Revision ID: 0006_carton_events
Revises: 0005_picking_flow
Create Date: 2026-06-25
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0006_carton_events"
down_revision: Union[str, None] = "0005_picking_flow"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "carton_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("carton_id", sa.String(36), nullable=False),
        sa.Column(
            "so_id",
            sa.Integer(),
            sa.ForeignKey("sales_orders.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("event_type", sa.String(32), nullable=False),
        sa.Column("ramp_id", sa.Integer(), nullable=True),
        sa.Column("carrier", sa.String(64), nullable=True),
        sa.Column("station_id", sa.String(32), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_carton_events_carton_id", "carton_events", ["carton_id"])
    op.create_index("ix_carton_events_so_id", "carton_events", ["so_id"])
    op.create_index("ix_carton_events_created_at", "carton_events", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_carton_events_created_at", "carton_events")
    op.drop_index("ix_carton_events_so_id", "carton_events")
    op.drop_index("ix_carton_events_carton_id", "carton_events")
    op.drop_table("carton_events")
