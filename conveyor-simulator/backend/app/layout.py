from __future__ import annotations

import math

from .models import Segment, Waypoint

VIEWBOX_WIDTH = 1400
VIEWBOX_HEIGHT = 900


def _seg_length(waypoints: list[Waypoint]) -> float:
    total = 0.0
    for i in range(1, len(waypoints)):
        dx = waypoints[i].x - waypoints[i - 1].x
        dy = waypoints[i].y - waypoints[i - 1].y
        total += math.sqrt(dx * dx + dy * dy)
    return max(total, 1.0)


def _seg(
    seg_id: str,
    seg_type: str,
    pts: list[tuple[float, float]],
    next_segs: list[str],
    station_id: str | None = None,
    ramp_id: int | None = None,
    speed_override: float | None = None,
) -> Segment:
    waypoints = [Waypoint(x, y) for x, y in pts]
    return Segment(
        id=seg_id,
        type=seg_type,
        waypoints=waypoints,
        length=_seg_length(waypoints),
        next_segments=next_segs,
        station_id=station_id,
        ramp_id=ramp_id,
        speed_override=speed_override,
    )


# SVG layout: 1400x900
# y=80   induction belt (top horizontal)
# y=300  pick stations (STA-01 at x=280, STA-02 at x=700, STA-03 at x=1120)
# y=420  post-pick merge belt
# y=540  closing machines (CLOSER-01 at x=420, CLOSER-02 at x=980)
# y=660  sorter feed belt
# y=720  sorter
# y=820  dispatch ramps (10 ramps, x from 70 spaced 130px)

_SEGMENTS: list[Segment] = [
    # Induction belt: wide horizontal at top
    _seg("induction", "belt",
         [(100, 80), (1300, 80)],
         ["spur_sta_01", "spur_sta_02", "spur_sta_03"]),

    # Station spurs (drop from induction down to station level)
    _seg("spur_sta_01", "spur",
         [(280, 80), (280, 260)],
         ["sta_01"], station_id="STA-01"),
    _seg("spur_sta_02", "spur",
         [(700, 80), (700, 260)],
         ["sta_02"], station_id="STA-02"),
    _seg("spur_sta_03", "spur",
         [(1120, 80), (1120, 260)],
         ["sta_03"], station_id="STA-03"),

    # Pick stations (small dwell rectangles)
    _seg("sta_01", "station",
         [(280, 260), (280, 380)],
         ["post_pick"], station_id="STA-01", speed_override=0.0),
    _seg("sta_02", "station",
         [(700, 260), (700, 380)],
         ["post_pick"], station_id="STA-02", speed_override=0.0),
    _seg("sta_03", "station",
         [(1120, 260), (1120, 380)],
         ["post_pick"], station_id="STA-03", speed_override=0.0),

    # Post-pick merge belt: horizontal at y=420
    _seg("post_pick", "belt",
         [(200, 420), (1200, 420)],
         ["spur_cls_01", "spur_cls_02"]),

    # Closer spurs
    _seg("spur_cls_01", "spur",
         [(420, 420), (420, 500)],
         ["cls_01"]),
    _seg("spur_cls_02", "spur",
         [(980, 420), (980, 500)],
         ["cls_02"]),

    # Closing machines (dwell)
    _seg("cls_01", "closer",
         [(420, 500), (420, 620)],
         ["sorter_feed"], speed_override=0.0),
    _seg("cls_02", "closer",
         [(980, 500), (980, 620)],
         ["sorter_feed"], speed_override=0.0),

    # Sorter feed belt: horizontal connecting closers to sorter
    _seg("sorter_feed", "belt",
         [(420, 660), (980, 660)],
         ["sorter"]),

    # Sorter (diagonal junction box)
    _seg("sorter", "sorter",
         [(700, 660), (700, 760)],
         [f"ramp_{n:02d}" for n in range(1, 11)]),

    # Ramps 1–10: fan out at the bottom
    *[
        _seg(f"ramp_{n:02d}", "ramp",
             [(70 + (n - 1) * 130, 760), (70 + (n - 1) * 130, 860)],
             [],
             ramp_id=n)
        for n in range(1, 11)
    ],
]

# Station exit connections: sta_XX → post_pick via a short merge path
_STA_TO_POST_PICK: dict[str, Segment] = {
    "sta_01": _seg("merge_sta_01", "belt",
                   [(280, 380), (200, 420)], ["post_pick"]),
    "sta_02": _seg("merge_sta_02", "belt",
                   [(700, 380), (700, 420)], ["post_pick"]),
    "sta_03": _seg("merge_sta_03", "belt",
                   [(1120, 380), (1200, 420)], ["post_pick"]),
}
_SEGMENTS.extend(_STA_TO_POST_PICK.values())

LAYOUT: dict[str, Segment] = {seg.id: seg for seg in _SEGMENTS}

# Which spur connects the induction belt to each station
INDUCTION_BRANCHES: dict[str, str] = {
    "STA-01": "spur_sta_01",
    "STA-02": "spur_sta_02",
    "STA-03": "spur_sta_03",
}

# Which spur connects the post-pick belt to each closer
CLOSER_BRANCHES: dict[str, str] = {
    "CLOSER-01": "spur_cls_01",
    "CLOSER-02": "spur_cls_02",
}

# Which station segment id connects to which merge segment
STATION_EXIT: dict[str, str] = {
    "sta_01": "merge_sta_01",
    "sta_02": "merge_sta_02",
    "sta_03": "merge_sta_03",
}

CLOSERS = ["CLOSER-01", "CLOSER-02"]


def get_layout_json() -> dict:
    return {
        "viewbox_width": VIEWBOX_WIDTH,
        "viewbox_height": VIEWBOX_HEIGHT,
        "segments": {
            seg_id: {
                "id": seg.id,
                "type": seg.type,
                "waypoints": [{"x": w.x, "y": w.y} for w in seg.waypoints],
                "length": seg.length,
                "next_segments": seg.next_segments,
                "station_id": seg.station_id,
                "ramp_id": seg.ramp_id,
            }
            for seg_id, seg in LAYOUT.items()
        },
        "station_ids": list(INDUCTION_BRANCHES.keys()),
        "closer_ids": CLOSERS,
        "ramp_ids": list(range(1, 11)),
    }
