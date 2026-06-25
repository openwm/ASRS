from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal


ConveyorStatus = Literal["traveling", "waiting_pick", "waiting_close", "on_ramp"]


@dataclass
class Waypoint:
    x: float
    y: float


@dataclass
class Segment:
    id: str
    type: str  # "belt" | "spur" | "station" | "closer" | "sorter_feed" | "sorter" | "ramp"
    waypoints: list[Waypoint]
    length: float
    next_segments: list[str]
    station_id: str | None = None
    ramp_id: int | None = None
    speed_override: float | None = None


@dataclass
class ConveyorCarton:
    id: str
    so_id: int
    station_id: str
    segment_id: str
    position: float  # 0.0–1.0 along segment
    status: ConveyorStatus
    carrier: str | None
    created_at: datetime
    sscc: str = ""
    closer_id: str | None = None
    ramp_id: int | None = None
    closer_dwell_started: datetime | None = None
