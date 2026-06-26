from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone

import httpx
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from . import state
from .config import BELT_SPEED, CLOSER_DWELL, CORS_ORIGINS, OPENWM_URL, TICK_INTERVAL
from .layout import (
    CLOSER_BRANCHES,
    CLOSER_TO_SORTER_FEED,
    CLOSERS,
    INDUCTION_BRANCHES,
    LAYOUT,
    STATION_EXIT,
    get_layout_json,
)
from .models import ConveyorCarton, ConveyorStatus
from .router import router

app = FastAPI(title="Conveyor Simulator")

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS.split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)


# ── WebSocket endpoint ────────────────────────────────────────────────────────

@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket) -> None:
    await ws.accept()
    state.ws_clients.add(ws)
    try:
        await ws.send_text(json.dumps(_build_update()))
        while True:
            await ws.receive_text()  # keep-alive / ignore client messages
    except WebSocketDisconnect:
        pass
    finally:
        state.ws_clients.discard(ws)


# ── Tick loop ─────────────────────────────────────────────────────────────────

@app.on_event("startup")
async def start_tick() -> None:
    asyncio.create_task(_tick_loop())


async def _tick_loop() -> None:
    while True:
        await asyncio.sleep(TICK_INTERVAL)
        changed = False
        for carton in list(state.cartons.values()):
            changed |= await _advance_carton(carton)
        if changed:
            await _broadcast_state()


async def _advance_carton(carton: ConveyorCarton) -> bool:
    seg = LAYOUT.get(carton.segment_id)
    if seg is None:
        return False

    if carton.status == "traveling":
        speed = seg.speed_override if seg.speed_override is not None else BELT_SPEED
        if speed == 0.0:
            return False
        increment = speed * TICK_INTERVAL / seg.length
        new_pos = min(1.0, carton.position + increment)
        if new_pos != carton.position:
            carton.position = new_pos
            if carton.position >= 1.0:
                await _handle_segment_end(carton)
            return True

    elif carton.status == "waiting_close":
        if carton.closer_dwell_started is not None:
            elapsed = (
                datetime.now(timezone.utc) - carton.closer_dwell_started
            ).total_seconds()
            if elapsed >= CLOSER_DWELL:
                carton.status = "traveling"
                carton.segment_id = CLOSER_TO_SORTER_FEED.get(
                    carton.closer_id or "", "sorter_feed_1"
                )
                carton.position = 0.0
                carton.closer_dwell_started = None
                return True

    return False


async def _handle_segment_end(carton: ConveyorCarton) -> None:
    seg = LAYOUT[carton.segment_id]

    # ── Induction belt: branch at each station spur (round-robin routing) ──
    if seg.id == "induction_A":
        carton.segment_id = "spur_sta_01" if carton.station_id == "STA-01" else "induction_B"
        carton.position = 0.0

    elif seg.id == "induction_B":
        carton.segment_id = "spur_sta_02" if carton.station_id == "STA-02" else "induction_C"
        carton.position = 0.0

    elif seg.id == "induction_C":
        carton.segment_id = "spur_sta_03"
        carton.position = 0.0

    elif seg.type == "spur" and seg.station_id is not None:
        # Arrived at pick station
        sta_seg = seg.station_id.lower().replace("-", "_")
        carton.segment_id = sta_seg
        carton.position = 0.0
        carton.status = "waiting_pick"
        asyncio.create_task(_notify_wcs_at_station(carton.id))

    elif seg.type == "station":
        # Exiting station → merge path → post_pick
        merge_seg = STATION_EXIT.get(seg.id)
        if merge_seg:
            carton.segment_id = merge_seg
            carton.position = 0.0

    elif seg.id in ("merge_sta_01", "merge_sta_02", "merge_sta_03"):
        carton.segment_id = "post_pick"
        carton.position = 0.0

    elif seg.id == "post_pick":
        closer = _pick_least_busy_closer()
        carton.closer_id = closer
        spur = CLOSER_BRANCHES[closer]
        carton.segment_id = spur
        carton.position = 0.0

    elif seg.type == "spur" and seg.station_id is None and seg.ramp_id is None:
        # Closer spur → closer
        if "cls_01" in seg.id:
            carton.segment_id = "cls_01"
        else:
            carton.segment_id = "cls_02"
        carton.position = 0.0
        carton.status = "waiting_close"
        carton.closer_dwell_started = datetime.now(timezone.utc)

    elif seg.type == "closer":
        # Safety fallback: dwell timer in _advance_carton handles this normally
        carton.segment_id = CLOSER_TO_SORTER_FEED.get(
            carton.closer_id or "", "sorter_feed_1"
        )
        carton.position = 0.0

    # ── Sorter loop (clockwise) ──────────────────────────────────────────────
    elif seg.id in ("sorter_feed_1", "sorter_feed_2"):
        carton.segment_id = "sorter_entry"
        carton.position = 0.0

    elif seg.id == "sorter_entry":
        carton.segment_id = "sorter_loop_top_R"
        carton.position = 0.0

    elif seg.id == "sorter_loop_top_R":
        carton.segment_id = "sorter_loop_right"
        carton.position = 0.0

    elif seg.id == "sorter_loop_right":
        carton.segment_id = "sorter_divert_10"
        carton.position = 0.0

    elif seg.id.startswith("sorter_divert_"):
        # next_segments[0] = ramp exit, next_segments[1] = continue in loop
        ramp_num = int(seg.id.split("_")[-1])
        if carton.ramp_id is not None and carton.ramp_id == ramp_num:
            carton.segment_id = f"ramp_{ramp_num:02d}"
        else:
            carton.segment_id = seg.next_segments[-1]
        carton.position = 0.0

    elif seg.id == "sorter_loop_left":
        carton.segment_id = "sorter_loop_top_L"
        carton.position = 0.0

    elif seg.id == "sorter_loop_top_L":
        carton.segment_id = "sorter_loop_top_R"
        carton.position = 0.0

    elif seg.type == "ramp":
        carton.status = "on_ramp"
        carton.position = 1.0
        asyncio.create_task(_notify_wcs_sorted(carton.id))


def _pick_least_busy_closer() -> str:
    counts = {closer: 0 for closer in CLOSERS}
    for c in state.cartons.values():
        if c.closer_id and c.status in ("waiting_close", "traveling"):
            seg = LAYOUT.get(c.segment_id)
            if seg and seg.type in ("spur", "closer") and seg.station_id is None:
                if c.closer_id in counts:
                    counts[c.closer_id] += 1
    return min(counts, key=lambda k: counts[k])


# ── Broadcast helpers ─────────────────────────────────────────────────────────

def _build_update() -> dict:
    carton_list = [
        {
            "id": c.id,
            "so_id": c.so_id,
            "segment_id": c.segment_id,
            "position": c.position,
            "status": c.status,
            "station_id": c.station_id,
            "closer_id": c.closer_id,
            "ramp_id": c.ramp_id,
            "carrier": c.carrier,
        }
        for c in state.cartons.values()
    ]

    stations_state = []
    for sta_id in INDUCTION_BRANCHES.keys():
        sta_seg = sta_id.lower().replace("-", "_")
        carton_at = next(
            (c.id for c in state.cartons.values()
             if c.segment_id == sta_seg and c.status == "waiting_pick"),
            None,
        )
        stations_state.append({
            "id": sta_id,
            "status": "waiting_pick" if carton_at else "idle",
            "carton_id": carton_at,
        })

    closers_state = []
    for closer in CLOSERS:
        spur = CLOSER_BRANCHES[closer]
        seg_map = {"CLOSER-01": "cls_01", "CLOSER-02": "cls_02"}
        carton_at = next(
            (c.id for c in state.cartons.values()
             if c.segment_id in (spur, seg_map[closer]) and c.status in ("waiting_close", "traveling")),
            None,
        )
        closers_state.append({
            "id": closer,
            "status": "busy" if carton_at else "idle",
            "carton_id": carton_at,
        })

    ramps_state = []
    for ramp_id in range(1, 11):
        seg_id = f"ramp_{ramp_id:02d}"
        on_ramp = [
            c.id for c in state.cartons.values()
            if c.segment_id == seg_id and c.status == "on_ramp"
        ]
        ramps_state.append({
            "id": ramp_id,
            "carton_count": len(on_ramp),
            "carton_ids": on_ramp,
        })

    return {
        "type": "conveyor_update",
        "cartons": carton_list,
        "stations": stations_state,
        "closers": closers_state,
        "ramps": ramps_state,
    }


async def _broadcast_state() -> None:
    if not state.ws_clients:
        return
    payload = json.dumps(_build_update())
    dead: set = set()
    for ws in list(state.ws_clients):
        try:
            await ws.send_text(payload)
        except Exception:
            dead.add(ws)
    state.ws_clients -= dead


# ── WCS integration callbacks ─────────────────────────────────────────────────

async def _notify_wcs_at_station(carton_id: str) -> None:
    async with httpx.AsyncClient() as client:
        try:
            await client.post(
                f"{OPENWM_URL}/api/wcs/cartons/{carton_id}/at-station",
                timeout=3.0,
            )
        except Exception as exc:
            print(f"[SIM] WCS at-station callback failed ({exc})")


async def _notify_wcs_sorted(carton_id: str) -> None:
    async with httpx.AsyncClient() as client:
        try:
            await client.post(
                f"{OPENWM_URL}/api/wcs/cartons/{carton_id}/sorted",
                timeout=3.0,
            )
        except Exception as exc:
            print(f"[SIM] WCS sorted callback failed ({exc})")


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "cartons": len(state.cartons)}
