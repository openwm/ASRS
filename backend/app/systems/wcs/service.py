from __future__ import annotations

import asyncio
import random
import uuid
from datetime import datetime, timedelta, timezone
from functools import partial

import httpx
from sqlalchemy import select

from app.core.config import settings
from .redis_client import get_redis
from .schemas import (
    CartonConveyorStatus,
    CreateTaskRequest,
    DispatchRamp,
    OutboundCarton,
    PickTask,
    StationQueue,
    StationSummary,
)

STATIONS = ["STA-01", "STA-02", "STA-03"]
MAX_QUEUE_DEPTH = 5
MAX_AMR_COUNT = 3
REFILL_THRESHOLD = 3

_station_rr_idx: int = 0  # round-robin counter for station assignment

CARRIER_RAMP_GROUPS: dict[str, list[int]] = {
    "FedEx": [1, 2, 3],
    "UPS":   [4, 5, 6],
    "DHL":   [7, 8, 9],
}
DEFAULT_RAMP = 10


# -- Redis key helpers --------------------------------------------------------

def _task_key(task_id: str) -> str:
    return f"wcs:task:{task_id}"

def _queue_key(sid: str) -> str:
    return f"wcs:station:{sid}:queue"

def _at_dock_key(sid: str) -> str:
    return f"wcs:station:{sid}:at_dock"

def _amr_key(sid: str) -> str:
    return f"wcs:station:{sid}:amr_count"

def _picks_key(sid: str) -> str:
    return f"wcs:station:{sid}:picks"

def _carton_key(carton_id: str) -> str:
    return f"wcs:carton:{carton_id}"

def _so_carton_key(so_id: int) -> str:
    return f"wcs:so:{so_id}:carton"

def _station_carton_key(sid: str) -> str:
    return f"wcs:station:{sid}:active_carton"

def _ramp_cartons_key(ramp_id: int) -> str:
    return f"wcs:ramp:{ramp_id}:cartons"


# -- SSCC generation ----------------------------------------------------------

def _gs1_check_digit(digits17: str) -> str:
    total = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(digits17)))
    return str((10 - total % 10) % 10)


def _generate_sscc() -> str:
    """Generate a valid 18-digit GS1 SSCC (Serial Shipping Container Code)."""
    serial = f"{random.randint(0, 999_999_999):09d}"
    raw17 = "3" + "0987654" + serial
    return raw17 + _gs1_check_digit(raw17)


# -- Exceptions ---------------------------------------------------------------

class WCSError(Exception):
    pass

class NoCapacityError(WCSError):
    pass


# -- Station bootstrap --------------------------------------------------------

async def seed_stations() -> None:
    r = get_redis()
    for sid in STATIONS:
        await r.sadd("wcs:stations", sid)
        await r.setnx(_amr_key(sid), 0)


# -- Internal helpers ---------------------------------------------------------

async def _get_task(task_id: str) -> PickTask:
    r = get_redis()
    data = await r.hgetall(_task_key(task_id))
    if not data:
        raise WCSError(f"Task {task_id} not found")
    return PickTask(
        id=data["id"],
        order_id=int(data["order_id"]),
        order_line_id=int(data["order_line_id"]),
        product_id=int(data["product_id"]),
        product_sku=data["product_sku"],
        quantity=int(data["quantity"]),
        deadline=datetime.fromisoformat(data["deadline"]),
        priority_score=float(data["priority_score"]),
        station_id=data["station_id"],
        status=data["status"],
        created_at=datetime.fromisoformat(data["created_at"]),
        updated_at=datetime.fromisoformat(data["updated_at"]),
    )


async def _save_task(task: PickTask) -> None:
    r = get_redis()
    await r.hset(_task_key(task.id), mapping={
        "id": task.id,
        "order_id": str(task.order_id),
        "order_line_id": str(task.order_line_id),
        "product_id": str(task.product_id),
        "product_sku": task.product_sku,
        "quantity": str(task.quantity),
        "deadline": task.deadline.isoformat(),
        "priority_score": str(task.priority_score),
        "station_id": task.station_id,
        "status": task.status,
        "created_at": task.created_at.isoformat(),
        "updated_at": task.updated_at.isoformat(),
    })


async def _rolling_picks_per_hour(sid: str) -> float:
    r = get_redis()
    since = (datetime.now(timezone.utc) - timedelta(hours=1)).timestamp()
    count = await r.zcount(_picks_key(sid), since, "+inf")
    return float(count)


async def _station_stats(sid: str) -> StationSummary:
    r = get_redis()
    queue_depth = (await r.zcard(_queue_key(sid))) + (await r.zcard(_at_dock_key(sid)))
    amr_count = int(await r.get(_amr_key(sid)) or 0)
    picks_hr = await _rolling_picks_per_hour(sid)
    return StationSummary(
        station_id=sid,
        queue_depth=queue_depth,
        amr_count=amr_count,
        picks_per_hour=picks_hr,
    )


async def _promote_to_at_dock(sid: str) -> None:
    r = get_redis()
    result = await r.zpopmin(_queue_key(sid), 1)
    if not result:
        return
    task_id, score = result[0]
    now = datetime.now(timezone.utc)
    await r.zadd(_at_dock_key(sid), {task_id: score})
    task = await _get_task(task_id)
    task.status = "at_dock"
    task.updated_at = now
    await _save_task(task)


async def _assign_ramp(carrier: str | None) -> int:
    r = get_redis()
    group = CARRIER_RAMP_GROUPS.get(carrier or "", [DEFAULT_RAMP])
    loads = [(n, await r.scard(_ramp_cartons_key(n))) for n in group]
    return min(loads, key=lambda x: x[1])[0]


def _get_carrier_for_so_sync(so_id: int) -> str | None:
    from app.core.db import SessionLocal
    from app.systems.wms.outbound.models import Shipment
    db = SessionLocal()
    try:
        shipment = db.execute(
            select(Shipment).where(Shipment.so_id == so_id)
        ).scalar_one_or_none()
        return shipment.carrier if shipment else None
    finally:
        db.close()


def _write_carton_event_sync(
    carton_id: str,
    so_id: int,
    event_type: str,
    ramp_id: int | None,
    carrier: str | None,
    station_id: str | None,
) -> None:
    from app.core.db import SessionLocal
    from app.systems.wcs.models import CartonEvent
    db = SessionLocal()
    try:
        db.add(CartonEvent(
            carton_id=carton_id,
            so_id=so_id,
            event_type=event_type,
            ramp_id=ramp_id,
            carrier=carrier,
            station_id=station_id,
        ))
        db.commit()
    finally:
        db.close()


async def _log_carton_event(
    carton_id: str,
    so_id: int,
    event_type: str,
    ramp_id: int | None = None,
    carrier: str | None = None,
    station_id: str | None = None,
) -> None:
    loop = asyncio.get_event_loop()
    fn = partial(
        _write_carton_event_sync, carton_id, so_id, event_type, ramp_id, carrier, station_id
    )
    await loop.run_in_executor(None, fn)


# -- Public service functions -------------------------------------------------

async def list_stations() -> list[StationSummary]:
    r = get_redis()
    station_ids = sorted(await r.smembers("wcs:stations"))
    return [await _station_stats(sid) for sid in station_ids]


async def create_task(req: CreateTaskRequest) -> PickTask:
    stations = await list_stations()
    eligible = [
        s for s in stations
        if s.queue_depth < MAX_QUEUE_DEPTH and s.amr_count < MAX_AMR_COUNT
    ]
    if not eligible:
        raise NoCapacityError("All stations are at capacity")

    best = min(eligible, key=lambda s: (s.queue_depth, s.amr_count))
    sid = best.station_id

    score = req.deadline.timestamp()
    now = datetime.now(timezone.utc)

    task = PickTask(
        id=str(uuid.uuid4()),
        order_id=req.order_id,
        order_line_id=req.order_line_id,
        product_id=req.product_id,
        product_sku=req.product_sku,
        quantity=req.quantity,
        deadline=req.deadline,
        priority_score=score,
        station_id=sid,
        status="queued",
        created_at=now,
        updated_at=now,
    )

    r = get_redis()
    await _save_task(task)
    await r.zadd(_queue_key(sid), {task.id: score})
    await r.incr(_amr_key(sid))

    if await r.zcard(_at_dock_key(sid)) == 0:
        await _promote_to_at_dock(sid)

    return await _get_task(task.id)


async def get_station_queue(station_id: str) -> StationQueue:
    r = get_redis()

    at_dock_items = await r.zrange(_at_dock_key(station_id), 0, -1, withscores=False)
    queued_items = await r.zrange(_queue_key(station_id), 0, -1, withscores=False)

    tasks: list[PickTask] = []
    for tid in [*at_dock_items, *queued_items]:
        try:
            tasks.append(await _get_task(tid))
        except WCSError:
            pass

    stats = await _station_stats(station_id)
    return StationQueue(
        station_id=station_id,
        tasks=tasks,
        queue_depth=stats.queue_depth,
        amr_count=stats.amr_count,
        picks_per_hour=stats.picks_per_hour,
    )


async def advance_task(station_id: str, task_id: str) -> PickTask:
    r = get_redis()
    task = await _get_task(task_id)

    if task.station_id != station_id:
        raise WCSError(f"Task {task_id} belongs to station {task.station_id}")
    if task.status != "at_dock":
        raise WCSError(f"Task {task_id} is '{task.status}', expected 'at_dock'")

    await r.zrem(_at_dock_key(station_id), task_id)
    task.status = "picking"
    task.updated_at = datetime.now(timezone.utc)
    await _save_task(task)

    await _promote_to_at_dock(station_id)

    return task


async def complete_task(station_id: str, task_id: str) -> PickTask:
    r = get_redis()
    task = await _get_task(task_id)

    if task.station_id != station_id:
        raise WCSError(f"Task {task_id} belongs to station {task.station_id}")
    if task.status != "picking":
        raise WCSError(f"Task {task_id} is '{task.status}', expected 'picking'")

    now = datetime.now(timezone.utc)
    task.status = "completed"
    task.updated_at = now
    await _save_task(task)

    await r.zadd(_picks_key(station_id), {f"{task_id}:{now.timestamp()}": now.timestamp()})
    cutoff = (now - timedelta(hours=2)).timestamp()
    await r.zremrangebyscore(_picks_key(station_id), "-inf", cutoff)

    cur = int(await r.get(_amr_key(station_id)) or 0)
    await r.set(_amr_key(station_id), max(0, cur - 1))

    await _patch_wms_order_line(task)

    queue_depth = await r.zcard(_queue_key(station_id))
    if queue_depth < REFILL_THRESHOLD:
        _log_refill(station_id, int(queue_depth))

    so_carton_id = await r.get(_so_carton_key(task.order_id))
    if so_carton_id:
        try:
            carton = await get_carton(so_carton_id)
            if carton.status not in ("closed", "sorted", "dispatched"):
                all_done = True
                for tid in carton.task_ids:
                    try:
                        t = await _get_task(tid)
                        if t.status not in ("completed", "exception"):
                            all_done = False
                            break
                    except WCSError:
                        pass
                if all_done:
                    asyncio.create_task(close_carton(task.order_id, so_carton_id))
        except WCSError:
            pass

    return task


async def exception_task(station_id: str, task_id: str) -> PickTask:
    r = get_redis()
    task = await _get_task(task_id)

    if task.station_id != station_id:
        raise WCSError(f"Task {task_id} belongs to station {task.station_id}")
    if task.status in ("completed", "exception"):
        raise WCSError(f"Task {task_id} is already in terminal state '{task.status}'")

    await r.zrem(_at_dock_key(station_id), task_id)
    await r.zrem(_queue_key(station_id), task_id)

    task.status = "exception"
    task.updated_at = datetime.now(timezone.utc)
    await _save_task(task)

    cur = int(await r.get(_amr_key(station_id)) or 0)
    await r.set(_amr_key(station_id), max(0, cur - 1))

    at_dock_items = await r.zrange(_at_dock_key(station_id), 0, 0, withscores=False)
    if at_dock_items:
        next_id = at_dock_items[0]
        await r.zrem(_at_dock_key(station_id), next_id)
        next_task = await _get_task(next_id)
        next_task.status = "picking"
        next_task.updated_at = datetime.now(timezone.utc)
        await _save_task(next_task)
    else:
        await _promote_to_at_dock(station_id)

    return task


# -- Carton management --------------------------------------------------------

async def create_carton(so_id: int, so_lines_data: list[dict]) -> OutboundCarton:
    global _station_rr_idx
    stations = await list_stations()
    eligible = [
        s for s in stations
        if s.queue_depth < MAX_QUEUE_DEPTH and s.amr_count < MAX_AMR_COUNT
    ]
    if not eligible:
        raise NoCapacityError("All stations at capacity -- cannot create carton")

    eligible_ids = {s.station_id for s in eligible}
    station_by_id = {s.station_id: s for s in stations}
    n = len(STATIONS)
    home_station = None
    for _ in range(n):
        candidate = STATIONS[_station_rr_idx % n]
        _station_rr_idx = (_station_rr_idx + 1) % n
        if candidate in eligible_ids:
            home_station = station_by_id[candidate]
            break
    if home_station is None:
        home_station = min(eligible, key=lambda s: (s.queue_depth, s.amr_count))

    now = datetime.now(timezone.utc)
    deadline = now + timedelta(hours=24)
    carton_id = str(uuid.uuid4())
    sscc = _generate_sscc()
    task_ids: list[str] = []

    for line in so_lines_data:
        req = CreateTaskRequest(
            order_id=so_id,
            order_line_id=line["id"],
            product_id=line["product_id"],
            product_sku=line["product_sku"],
            quantity=line["qty_ordered"],
            deadline=deadline,
        )
        task = await create_task(req)
        task_ids.append(task.id)

    r = get_redis()
    await r.hset(_carton_key(carton_id), mapping={
        "id": carton_id,
        "so_id": str(so_id),
        "station_id": home_station.station_id,
        "status": "created",
        "task_ids": ",".join(task_ids),
        "created_at": now.isoformat(),
        "sscc": sscc,
    })
    await r.set(_so_carton_key(so_id), carton_id)
    await r.set(_station_carton_key(home_station.station_id), carton_id)

    asyncio.create_task(
        _dispatch_carton_to_conveyor(carton_id, so_id, home_station.station_id, sscc)
    )
    asyncio.create_task(
        _log_carton_event(carton_id, so_id, "created", station_id=home_station.station_id)
    )

    return OutboundCarton(
        id=carton_id,
        so_id=so_id,
        station_id=home_station.station_id,
        status="created",
        task_ids=task_ids,
        created_at=now,
        sscc=sscc,
    )


async def get_carton(carton_id: str) -> OutboundCarton:
    r = get_redis()
    data = await r.hgetall(_carton_key(carton_id))
    if not data:
        raise WCSError(f"Carton {carton_id} not found")
    return OutboundCarton(
        id=data["id"],
        so_id=int(data["so_id"]),
        station_id=data["station_id"],
        status=data["status"],
        task_ids=[t for t in data["task_ids"].split(",") if t],
        created_at=datetime.fromisoformat(data["created_at"]),
        sscc=data.get("sscc", ""),
        ramp_id=int(data["ramp_id"]) if data.get("ramp_id") else None,
        carrier=data.get("carrier") or None,
        closed_at=datetime.fromisoformat(data["closed_at"]) if data.get("closed_at") else None,
        sorted_at=datetime.fromisoformat(data["sorted_at"]) if data.get("sorted_at") else None,
        dispatched_at=datetime.fromisoformat(data["dispatched_at"]) if data.get("dispatched_at") else None,
    )


async def get_station_active_carton(station_id: str) -> OutboundCarton | None:
    r = get_redis()
    carton_id = await r.get(_station_carton_key(station_id))
    if not carton_id:
        return None
    try:
        return await get_carton(carton_id)
    except WCSError:
        return None


async def mark_carton_at_station(carton_id: str) -> OutboundCarton:
    r = get_redis()
    carton = await get_carton(carton_id)
    await r.hset(_carton_key(carton_id), "status", "conveyed_to_station")
    asyncio.create_task(
        _log_carton_event(carton_id, carton.so_id, "at_station", station_id=carton.station_id)
    )
    return await get_carton(carton_id)


async def close_carton(so_id: int, carton_id: str) -> OutboundCarton:
    loop = asyncio.get_event_loop()
    carrier = await loop.run_in_executor(None, _get_carrier_for_so_sync, so_id)

    ramp_id = await _assign_ramp(carrier)
    now = datetime.now(timezone.utc)

    r = get_redis()
    update: dict[str, str] = {
        "status": "closed",
        "ramp_id": str(ramp_id),
        "closed_at": now.isoformat(),
    }
    if carrier:
        update["carrier"] = carrier
    await r.hset(_carton_key(carton_id), mapping=update)
    await r.sadd(_ramp_cartons_key(ramp_id), carton_id)

    asyncio.create_task(
        _log_carton_event(carton_id, so_id, "closed", ramp_id=ramp_id, carrier=carrier)
    )
    asyncio.create_task(_notify_sim_picking_done(carton_id))
    asyncio.create_task(_notify_sim_ramp_assigned(carton_id, ramp_id))

    return await get_carton(carton_id)


async def mark_carton_sorted(carton_id: str) -> OutboundCarton:
    r = get_redis()
    carton = await get_carton(carton_id)
    now = datetime.now(timezone.utc)
    await r.hset(
        _carton_key(carton_id),
        mapping={"status": "sorted", "sorted_at": now.isoformat()},
    )
    asyncio.create_task(
        _log_carton_event(
            carton_id, carton.so_id, "sorted",
            ramp_id=carton.ramp_id, carrier=carton.carrier,
        )
    )
    return await get_carton(carton_id)


async def dispatch_ramp(ramp_id: int) -> list[OutboundCarton]:
    r = get_redis()
    carton_ids = list(await r.smembers(_ramp_cartons_key(ramp_id)))
    now = datetime.now(timezone.utc)
    results: list[OutboundCarton] = []
    for cid in carton_ids:
        try:
            carton = await get_carton(cid)
            await r.hset(
                _carton_key(cid),
                mapping={"status": "dispatched", "dispatched_at": now.isoformat()},
            )
            asyncio.create_task(
                _log_carton_event(
                    cid, carton.so_id, "dispatched",
                    ramp_id=ramp_id, carrier=carton.carrier,
                )
            )
            results.append(await get_carton(cid))
        except WCSError:
            pass
    await r.delete(_ramp_cartons_key(ramp_id))
    return results


async def list_ramps() -> list[DispatchRamp]:
    r = get_redis()
    ramp_to_carrier: dict[int, str] = {
        rid: carrier
        for carrier, rids in CARRIER_RAMP_GROUPS.items()
        for rid in rids
    }
    ramps: list[DispatchRamp] = []
    for ramp_id in range(1, 11):
        carton_ids = sorted(await r.smembers(_ramp_cartons_key(ramp_id)))
        ramps.append(DispatchRamp(
            ramp_id=ramp_id,
            carrier_affinity=ramp_to_carrier.get(ramp_id),
            carton_count=len(carton_ids),
            carton_ids=carton_ids,
        ))
    return ramps


async def get_ramp(ramp_id: int) -> DispatchRamp:
    r = get_redis()
    ramp_to_carrier: dict[int, str] = {
        rid: carrier
        for carrier, rids in CARRIER_RAMP_GROUPS.items()
        for rid in rids
    }
    carton_ids = sorted(await r.smembers(_ramp_cartons_key(ramp_id)))
    return DispatchRamp(
        ramp_id=ramp_id,
        carrier_affinity=ramp_to_carrier.get(ramp_id),
        carton_count=len(carton_ids),
        carton_ids=carton_ids,
    )


# -- Side-effects -------------------------------------------------------------

async def _patch_wms_order_line(task: PickTask) -> None:
    url = (
        f"{settings.WMS_API_URL}/api/wms/outbound"
        f"/sales-orders/{task.order_id}/lines/{task.order_line_id}"
    )
    async with httpx.AsyncClient() as client:
        try:
            await client.patch(
                url,
                json={"picked_qty": task.quantity},
                timeout=3.0,
            )
        except Exception as exc:
            print(f"[WCS] WMS patch skipped ({exc})")


async def _dispatch_carton_to_conveyor(
    carton_id: str, so_id: int, station_id: str, sscc: str = ""
) -> None:
    if not settings.CONVEYOR_SIMULATOR_URL:
        return
    async with httpx.AsyncClient() as client:
        try:
            await client.post(
                f"{settings.CONVEYOR_SIMULATOR_URL}/cartons",
                json={
                    "carton_id": carton_id,
                    "so_id": so_id,
                    "station_id": station_id,
                    "sscc": sscc,
                    "carrier": None,
                },
                timeout=2.0,
            )
        except Exception as exc:
            print(f"[WCS] Conveyor dispatch skipped ({exc})")


async def _notify_sim_picking_done(carton_id: str) -> None:
    if not settings.CONVEYOR_SIMULATOR_URL:
        return
    async with httpx.AsyncClient() as client:
        try:
            await client.post(
                f"{settings.CONVEYOR_SIMULATOR_URL}/cartons/{carton_id}/picking-done",
                timeout=2.0,
            )
        except Exception as exc:
            print(f"[WCS] Sim picking-done skipped ({exc})")


async def _notify_sim_ramp_assigned(carton_id: str, ramp_id: int) -> None:
    if not settings.CONVEYOR_SIMULATOR_URL:
        return
    async with httpx.AsyncClient() as client:
        try:
            await client.post(
                f"{settings.CONVEYOR_SIMULATOR_URL}/cartons/{carton_id}/ramp-assigned",
                json={"ramp_id": ramp_id},
                timeout=2.0,
            )
        except Exception as exc:
            print(f"[WCS] Sim ramp-assigned skipped ({exc})")


def _log_refill(station_id: str, depth: int) -> None:
    print(f"[WCS] Refill triggered -- {station_id} queue depth {depth} < {REFILL_THRESHOLD}")