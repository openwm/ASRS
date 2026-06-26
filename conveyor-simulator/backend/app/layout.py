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
# y=80    induction belt (split A/B/C with branch points at each station spur)
# y=300   pick stations (STA-01 at x=280, STA-02 at x=700, STA-03 at x=1120)
# y=420   post-pick merge belt
# y=540   closing machines (CLOSER-01 at x=420, CLOSER-02 at x=980)
# y=640   sorter feeds (cls_01→feed_1 right to center, cls_02→feed_2 left to center)
# y=670   sorter loop TOP (x=70..1300, clockwise)
# y=790   sorter loop BOTTOM with 10 divert gates (R10 right → R1 left)
# y=870   dispatch ramp slots

_SEGMENTS: list[Segment] = [
    # Induction belt: split at each station spur for visual round-robin routing
    _seg("induction_A", "belt",
         [(100, 80), (280, 80)],
         ["spur_sta_01", "induction_B"]),
    _seg("induction_B", "belt",
         [(280, 80), (700, 80)],
         ["spur_sta_02", "induction_C"]),
    _seg("induction_C", "belt",
         [(700, 80), (1120, 80)],
         ["spur_sta_03"]),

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

    # Pick stations (dwell — speed_override=0)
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

    # Closing machines (dwell — speed_override=0)
    _seg("cls_01", "closer",
         [(420, 500), (420, 640)],
         ["sorter_feed_1"], speed_override=0.0),
    _seg("cls_02", "closer",
         [(980, 500), (980, 640)],
         ["sorter_feed_2"], speed_override=0.0),

    # Sorter feeds: each closer has its own feed converging at center (700,640)
    _seg("sorter_feed_1", "belt",
         [(420, 640), (700, 640)],
         ["sorter_entry"]),
    _seg("sorter_feed_2", "belt",
         [(980, 640), (700, 640)],
         ["sorter_entry"]),

    # Sorter entry: short connector into loop top
    _seg("sorter_entry", "belt",
         [(700, 640), (700, 670)],
         ["sorter_loop_top_R"]),

    # Sorter loop — clockwise: right along top → down right → left across bottom
    #   → up left → right to center and repeat
    _seg("sorter_loop_top_R", "belt",
         [(700, 670), (1300, 670)],
         ["sorter_loop_right"]),
    _seg("sorter_loop_right", "belt",
         [(1300, 670), (1300, 790)],
         ["sorter_divert_10"]),

    # Loop bottom divert gates: right-to-left (R10 first, R1 last)
    # next_segments[0] = ramp exit, next_segments[1] = continue in loop
    _seg("sorter_divert_10", "belt", [(1300, 790), (1240, 790)],
         ["ramp_10", "sorter_divert_09"]),
    _seg("sorter_divert_09", "belt", [(1240, 790), (1110, 790)],
         ["ramp_09", "sorter_divert_08"]),
    _seg("sorter_divert_08", "belt", [(1110, 790), (980, 790)],
         ["ramp_08", "sorter_divert_07"]),
    _seg("sorter_divert_07", "belt", [(980, 790), (850, 790)],
         ["ramp_07", "sorter_divert_06"]),
    _seg("sorter_divert_06", "belt", [(850, 790), (720, 790)],
         ["ramp_06", "sorter_divert_05"]),
    _seg("sorter_divert_05", "belt", [(720, 790), (590, 790)],
         ["ramp_05", "sorter_divert_04"]),
    _seg("sorter_divert_04", "belt", [(590, 790), (460, 790)],
         ["ramp_04", "sorter_divert_03"]),
    _seg("sorter_divert_03", "belt", [(460, 790), (330, 790)],
         ["ramp_03", "sorter_divert_02"]),
    _seg("sorter_divert_02", "belt", [(330, 790), (200, 790)],
         ["ramp_02", "sorter_divert_01"]),
    _seg("sorter_divert_01", "belt", [(200, 790), (70, 790)],
         ["ramp_01", "sorter_loop_left"]),

    # Loop left side (recirculation) and return to center
    _seg("sorter_loop_left", "belt",
         [(70, 790), (70, 670)],
         ["sorter_loop_top_L"]),
    _seg("sorter_loop_top_L", "belt",
         [(70, 670), (700, 670)],
         ["sorter_loop_top_R"]),

    # Ramps 1–10: spurs dropping from loop bottom
    *[
        _seg(f"ramp_{n:02d}", "ramp",
             [(70 + (n - 1) * 130, 790), (70 + (n - 1) * 130, 870)],
             [],
             ramp_id=n)
        for n in range(1, 11)
    ],
]

# Station exit connections: sta_XX → post_pick via a short merge path
_STA_TO_POST_PICK: dict[str, Segment] = {
    "sta_01": _seg("merge_sta_01", "belt",
                   [(280, 380), (280, 420)], ["post_pick"]),
    "sta_02": _seg("merge_sta_02", "belt",
                   [(700, 380), (700, 420)], ["post_pick"]),
    "sta_03": _seg("merge_sta_03", "belt",
                   [(1120, 380), (1120, 420)], ["post_pick"]),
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

# Which sorter feed each closer routes to after dwell
CLOSER_TO_SORTER_FEED: dict[str, str] = {
    "CLOSER-01": "sorter_feed_1",
    "CLOSER-02": "sorter_feed_2",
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
