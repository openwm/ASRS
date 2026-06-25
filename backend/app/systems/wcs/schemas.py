from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

TaskStatus = Literal["queued", "at_dock", "picking", "completed", "exception"]

CartonConveyorStatus = Literal[
    "created",
    "conveyed_to_station",
    "picking",
    "closed",
    "sorted",
    "dispatched",
]


class CreateTaskRequest(BaseModel):
    order_id: int
    order_line_id: int
    product_id: int
    product_sku: str
    quantity: int
    deadline: datetime


class PickTask(BaseModel):
    id: str
    order_id: int
    order_line_id: int
    product_id: int
    product_sku: str
    quantity: int
    deadline: datetime
    priority_score: float
    station_id: str
    status: TaskStatus
    created_at: datetime
    updated_at: datetime


class StationQueue(BaseModel):
    station_id: str
    tasks: list[PickTask]
    queue_depth: int
    amr_count: int
    picks_per_hour: float


class StationSummary(BaseModel):
    station_id: str
    queue_depth: int
    amr_count: int
    picks_per_hour: float


class OutboundCarton(BaseModel):
    id: str
    so_id: int
    station_id: str
    status: CartonConveyorStatus
    task_ids: list[str]
    created_at: datetime
    sscc: str = ""
    ramp_id: int | None = None
    carrier: str | None = None
    closed_at: datetime | None = None
    sorted_at: datetime | None = None
    dispatched_at: datetime | None = None


class DispatchRamp(BaseModel):
    ramp_id: int
    carrier_affinity: str | None
    carton_count: int
    carton_ids: list[str]
