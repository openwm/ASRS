"""sales_orders: add departure_date and route columns

Revision ID: 0007_so_departure_route
Revises: 0006_carton_events
Create Date: 2026-06-26
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0007_so_departure_route"
down_revision: Union[str, None] = "0006_carton_events"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("sales_orders", sa.Column("departure_date", sa.Date(), nullable=True))
    op.add_column("sales_orders", sa.Column("route", sa.String(64), nullable=True))


def downgrade() -> None:
    op.drop_column("sales_orders", "route")
    op.drop_column("sales_orders", "departure_date")
