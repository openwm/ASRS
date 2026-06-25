from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base

CARTON_EVENT_TYPES = (
    "created", "at_station", "picked", "closed", "sorted", "dispatched"
)


class CartonEvent(Base):
    __tablename__ = "carton_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    carton_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    so_id: Mapped[int] = mapped_column(
        ForeignKey("sales_orders.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    ramp_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    carrier: Mapped[str | None] = mapped_column(String(64), nullable=True)
    station_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
