# Auto Packing, Conveying and Sorting — OpenWM

A warehouse management system that models a **physical belt-conveyor + sorter line** for outbound order fulfillment. Based on the Shelf-to-Person system in `../Shelf-to-Person/`, with the AMR simulator replaced by a Conveyor Simulator that visualises cartons traveling through pick stations, closing machines, a sorter, and 10 dispatch ramps.

---

## Quick start

```bash
cp .env.example .env
docker compose up --build
```

| URL | Service |
|---|---|
| http://localhost:5173 | Main WMS/WCS UI |
| http://localhost:5174 | Conveyor Simulator (live belt map) |
| http://localhost:8000/docs | API Swagger docs |
| http://localhost:5050 | pgAdmin (admin@openwm.dev / admin) |

---

## Stack

| Layer | Technology |
|---|---|
| Backend | Python 3.12, FastAPI, SQLAlchemy 2.x, Pydantic v2 |
| Database | PostgreSQL 16 |
| Cache / queue state | Redis 7 |
| Frontend | React 18, TypeScript, Vite, Tailwind CSS, shadcn/ui, TanStack Query |
| Conveyor simulator | Python 3.12 FastAPI (backend) + React 18 (frontend) |
| Infra | Docker Compose |

---

## Project layout

```
.
├── backend/                    WMS + WCS FastAPI app (port 8000)
│   ├── app/
│   │   ├── core/               DB engine, settings, FastAPI deps
│   │   ├── systems/
│   │   │   ├── wms/
│   │   │   │   ├── inventory/  Products, locations, stock, movements
│   │   │   │   ├── inbound/    Purchase orders, receipts
│   │   │   │   ├── outbound/   Sales orders, shipments
│   │   │   │   ├── planning/   Stock allocation, WCS release
│   │   │   │   └── reporting/  KPIs, dashboards
│   │   │   ├── wcs/            Pick task queue, carton lifecycle, sorter
│   │   │   ├── devices/        Picking station adapters
│   │   │   └── equipment/      Equipment registry
│   │   └── seed/               Demo data (50 products, 29 locations, 10 POs, 20 SOs)
│   └── alembic/versions/       6 migrations (0001–0006)
├── frontend/                   Main React UI (port 5173)
│   └── src/systems/
│       ├── wms/                Inventory, inbound, outbound, planning, reporting pages
│       ├── wcs/                Station queue manager, dispatch ramps overview
│       └── devices/            Picking station operator UI
└── conveyor-simulator/         Separate service (ports 8001 / 5174)
    ├── backend/app/
    │   ├── layout.py           Static segment graph (SVG 1400×900, 20+ segments)
    │   ├── models.py           ConveyorCarton dataclass
    │   ├── main.py             10 Hz tick loop + WebSocket broadcast
    │   └── router.py           REST endpoints + WCS callbacks
    └── frontend/src/
        ├── components/ConveyorMap.tsx   SVG belt map with animated cartons
        ├── components/RampPanel.tsx     10 ramp status cards
        ├── components/ControlPanel.tsx  Manual carton injection for testing
        └── hooks/useConveyor.ts         WebSocket + REST hooks
```

---

## Service ports

| Service | Port | Container name |
|---|---|---|
| WMS/WCS API | 8000 | `apcs-api` |
| Main frontend | 5173 | `apcs-web` |
| Conveyor simulator API | 8001 | `conveyor-sim-api` |
| Conveyor simulator UI | 5174 | `conveyor-sim-web` |
| PostgreSQL | 5432 | `apcs-db` |
| Redis | 6379 | `apcs-redis` |
| pgAdmin | 5050 | `apcs-pgadmin` |

---

## Database migrations

| File | What it adds |
|---|---|
| `0001_inventory.py` | products, locations, stock_items, stock_movements |
| `0002_inbound.py` | purchase_orders, po_lines, receipts, receipt_lines |
| `0003_outbound.py` | sales_orders, so_lines, shipments, shipment_lines |
| `0004_planning.py` | stock_items.status (AVAILABLE/ALLOCATED), planning_config |
| `0005_picking_flow.py` | so_lines.qty_picked, PICKING status, max_picking_orders |
| `0006_carton_events.py` | carton_events (conveyor lifecycle audit log) |

---

## WCS — carton lifecycle

Cartons travel through 6 states stored in Redis (key: `wcs:carton:{id}`):

```
created
  → conveyed_to_station  (conveyor sim calls POST /api/wcs/cartons/{id}/at-station)
  → picking              (first pick task advances to "picking")
  → closed               (all tasks completed; ramp assigned automatically)
  → sorted               (conveyor sim calls POST /api/wcs/cartons/{id}/sorted)
  → dispatched           (operator clicks "Dispatch All" on RampsOverview)
```

Each transition also writes a row to `carton_events` for audit.

### Sorter ramp assignment

When a carton closes, the WCS looks up the carrier on the shipment and assigns a ramp:

| Carrier | Ramps |
|---|---|
| FedEx | 1, 2, 3 |
| UPS | 4, 5, 6 |
| DHL | 7, 8, 9 |
| Other / unknown | 10 |

Within each group the least-loaded ramp is chosen.

### Key Redis keys

```
wcs:station:{sid}:queue        ZSET — queued pick tasks (score = deadline timestamp)
wcs:station:{sid}:at_dock      ZSET — tasks currently at dock
wcs:station:{sid}:amr_count    INT  — in-flight task count
wcs:station:{sid}:picks        ZSET — completed pick timestamps (rolling 2h window)
wcs:carton:{id}                HASH — carton state
wcs:so:{so_id}:carton          STRING — carton_id for a given SO
wcs:ramp:{n}:cartons           SET  — carton_ids currently on ramp n
```

---

## WCS API routes (new in this system)

```
POST /api/wcs/cartons/{id}/at-station   Conveyor sim → WCS: carton arrived at station
POST /api/wcs/cartons/{id}/sorted       Conveyor sim → WCS: carton reached its ramp
GET  /api/wcs/ramps                     List all 10 ramps with carton counts
GET  /api/wcs/ramps/{n}                 Single ramp status
POST /api/wcs/ramps/{n}/dispatch        Dispatch all cartons on a ramp
```

All Shelf-to-Person WCS endpoints are unchanged (`/stations`, `/tasks`, `/cartons/{id}`, etc.).

---

## Conveyor simulator

### Physical layout (SVG 1400×900)

```
y= 80  ── induction_A ──┬── induction_B ──┬── induction_C ──
                         ↓                 ↓                 ↓
y=300                 STA-01            STA-02            STA-03
                         │                 │                 │
y=420  ──────────────── POST-PICK BELT ─────────────────────
                    │                           │
y=540           CLOSER-01                   CLOSER-02
               feed_1→                       ←feed_2
y=640  ─────────────────── SORTER FEEDS (merge at x=700) ────
                                  ↓ sorter_entry
y=670  ──────────── SORTER LOOP TOP (→ right) ───────────────
       │                                                     │
y=790  ── R1 ─ R2 ─ R3 ─ R4 ─ R5 ─ R6 ─ R7 ─ R8 ─ R9 ─R10 (← left, divert gates)
       ↑                                                     │
y=670  ── LOOP LEFT (↑ recirculate) ── LOOP TOP L (→) ──────
                                                        ↑
y=800  [R01] [R02] [R03] [R04] [R05] [R06] [R07] [R08] [R09] [R10]
```

Station assignment is **round-robin** (STA-01 → STA-02 → STA-03 → STA-01 …), skipping stations that are at capacity.

### Tick loop behaviour

The 10 Hz loop moves each `traveling` carton along its segment at `BELT_SPEED` (default 60 SVG-px/s). At segment boundaries:

- **induction_A end** → branch to `spur_sta_01` if `station_id==STA-01`, else `induction_B`
- **induction_B end** → branch to `spur_sta_02` if `station_id==STA-02`, else `induction_C`
- **induction_C end** → always to `spur_sta_03`
- **Station spur end** → enter station; `status = waiting_pick`; notify WCS
- **Station end** (after `picking-done` callback) → pick least-busy closer; route to closer spur
- **Closer** → `status = waiting_close`; auto-advance after `CLOSER_DWELL` seconds (default 3s); routes to `sorter_feed_1` (CLOSER-01) or `sorter_feed_2` (CLOSER-02)
- **Sorter feeds** → converge to `sorter_entry` → enter `sorter_loop_top_R`
- **Sorter loop** → clockwise: top-R → right side → divert_10…divert_01 (exit if `ramp_id` matches) → loop_left → loop_top_L → top-R (recirculate if no match yet)
- **Ramp** → `status = on_ramp`; notify WCS

### Simulator REST endpoints

```
GET  /layout                     Segment graph + viewbox dimensions
GET  /cartons                    All active cartons
POST /cartons                    Inject carton at induction (called by WCS on create_carton)
POST /cartons/{id}/picking-done  Resume carton after pick confirmed
POST /cartons/{id}/ramp-assigned Set ramp_id so carton can exit sorter
POST /cartons/{id}/dispatch      Remove carton (manual / testing)
GET  /stations                   3 station statuses
GET  /closers                    2 closer statuses
GET  /ramps                      10 ramp statuses
WS   /ws                         Live state stream (JSON, 10 Hz)
```

---

## Frontend routes (main UI)

| Route | Component |
|---|---|
| `/` | Dashboard (KPIs, throughput, low-stock alerts) |
| `/inventory/*` | Products, locations, stock, movements |
| `/inbound/*` | Purchase orders, receive workflow |
| `/outbound/*` | Sales orders |
| `/planning` | Run planning, release to WCS |
| `/wcs/stations` | Station queue manager |
| `/wcs/ramps` | **Dispatch Ramps** (10 ramp cards, Dispatch All button) |
| `/equipment` | Equipment overview |
| `/devices` | Device overview |
| `/devices/picking/:stationId` | Picking station operator UI (STA-01, STA-02, STA-03) |

---

## Outbound order flow (end-to-end)

```
1. Create SO (POST /api/wms/outbound/sales-orders)
2. Run planning (POST /api/wms/planning/run)        → allocates stock
3. Release to WCS (POST /api/wms/planning/release)  → calls wcs.create_carton()
4. WCS notifies conveyor simulator                  → carton enters induction belt
5. Carton travels to pick station, pauses (waiting_pick)
6. Operator sees task on PickingStationPage; clicks "Confirm Pick"
7. WCS completes task; if all tasks done → close_carton()
   - Fetches carrier from shipment, assigns ramp, notifies simulator
8. Simulator routes carton: closer (3s dwell) → sorter → ramp
9. Operator dispatches ramp (POST /api/wcs/ramps/{n}/dispatch)
```

---

## Environment variables

Key vars in `.env` (see `.env.example` for full list):

```
CONVEYOR_SIMULATOR_URL   URL the WCS backend uses to reach the simulator
BELT_SPEED               SVG px/s for conveyor movement (default: 60)
TICK_INTERVAL            Simulator tick rate in seconds (default: 0.1)
CLOSER_DWELL             Seconds a carton spends at a closing machine (default: 3)
VITE_SIM_URL             Simulator REST base URL for the sim frontend
VITE_SIM_WS              Simulator WebSocket URL for the sim frontend
```
