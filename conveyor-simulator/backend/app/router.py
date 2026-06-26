from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from . import state
from .layout import CLOSER_BRANCHES, CLOSERS, INDUCTION_BRANCHES, STATION_EXIT, get_layout_json
from .models import ConveyorCarton

router = APIRouter()


class CreateCartonRequest(BaseModel):
    carton_id: str
    so_id: int
    station_id: str
    sscc: str = ""
    carrier: str | None = None


class RampAssignedRequest(BaseModel):
    ramp_id: int


@router.get("/layout")
async def get_layout() -> dict:
    return get_layout_json()


@router.get("/cartons")
async def list_cartons() -> list[dict]:
    return [_carton_to_dict(c) for c in state.cartons.values()]


@router.get("/cartons/{carton_id}")
async def get_carton(carton_id: str) -> dict:
    c = state.cartons.get(carton_id)
    if c is None:
        raise HTTPException(status_code=404, detail=f"Carton {carton_id} not found")
    return _carton_to_dict(c)


@router.post("/cartons", status_code=201)
async def create_carton(req: CreateCartonRequest) -> dict:
    if req.carton_id in state.cartons:
        return _carton_to_dict(state.cartons[req.carton_id])

    if req.station_id not in INDUCTION_BRANCHES:
        raise HTTPException(
            status_code=422,
            detail=f"Unknown station '{req.station_id}'. Valid: {list(INDUCTION_BRANCHES)}",
        )

    carton = ConveyorCarton(
        id=req.carton_id,
        so_id=req.so_id,
        station_id=req.station_id,
        segment_id="induction_A",
        position=0.0,
        status="traveling",
        carrier=req.carrier,
        created_at=datetime.now(timezone.utc),
        sscc=req.sscc,
    )
    state.cartons[carton.id] = carton
    return _carton_to_dict(carton)


@router.post("/cartons/{carton_id}/picking-done")
async def picking_done(carton_id: str) -> dict:
    c = state.cartons.get(carton_id)
    if c is None:
        raise HTTPException(status_code=404, detail=f"Carton {carton_id} not found")
    if c.status == "waiting_pick":
        # Station segments have speed_override=0 so the tick loop won't move the
        # carton. Jump directly to the merge belt so travel resumes immediately.
        merge_seg = STATION_EXIT.get(c.segment_id)
        if merge_seg:
            c.segment_id = merge_seg
            c.position = 0.0
        c.status = "traveling"
    return _carton_to_dict(c)


@router.post("/cartons/{carton_id}/ramp-assigned")
async def ramp_assigned(carton_id: str, body: RampAssignedRequest) -> dict:
    c = state.cartons.get(carton_id)
    if c is None:
        raise HTTPException(status_code=404, detail=f"Carton {carton_id} not found")
    c.ramp_id = body.ramp_id
    return _carton_to_dict(c)


@router.post("/cartons/{carton_id}/dispatch")
async def dispatch_carton(carton_id: str) -> dict:
    """Remove a carton from the simulator (manual testing / dispatch confirmation)."""
    c = state.cartons.pop(carton_id, None)
    if c is None:
        raise HTTPException(status_code=404, detail=f"Carton {carton_id} not found")
    return _carton_to_dict(c)


@router.get("/stations")
async def get_stations() -> list[dict]:
    results = []
    for sta_id in INDUCTION_BRANCHES.keys():
        sta_seg = sta_id.lower().replace("-", "_")
        carton_at = next(
            (c.id for c in state.cartons.values()
             if c.segment_id == sta_seg and c.status == "waiting_pick"),
            None,
        )
        results.append({
            "id": sta_id,
            "status": "waiting_pick" if carton_at else "idle",
            "carton_id": carton_at,
        })
    return results


@router.get("/closers")
async def get_closers() -> list[dict]:
    results = []
    for closer in CLOSERS:
        spur = CLOSER_BRANCHES[closer]
        seg_map = {"CLOSER-01": "cls_01", "CLOSER-02": "cls_02"}
        carton_at = next(
            (c.id for c in state.cartons.values()
             if c.segment_id in (spur, seg_map[closer])),
            None,
        )
        results.append({
            "id": closer,
            "status": "busy" if carton_at else "idle",
            "carton_id": carton_at,
        })
    return results


@router.get("/ramps")
async def get_ramps() -> list[dict]:
    results = []
    for ramp_id in range(1, 11):
        seg_id = f"ramp_{ramp_id:02d}"
        on_ramp = [
            c.id for c in state.cartons.values()
            if c.segment_id == seg_id and c.status == "on_ramp"
        ]
        results.append({
            "id": ramp_id,
            "carton_count": len(on_ramp),
            "carton_ids": on_ramp,
        })
    return results


def _carton_to_dict(c: ConveyorCarton) -> dict:
    return {
        "id": c.id,
        "so_id": c.so_id,
        "sscc": c.sscc,
        "station_id": c.station_id,
        "closer_id": c.closer_id,
        "ramp_id": c.ramp_id,
        "segment_id": c.segment_id,
        "position": c.position,
        "status": c.status,
        "carrier": c.carrier,
        "created_at": c.created_at.isoformat(),
    }
