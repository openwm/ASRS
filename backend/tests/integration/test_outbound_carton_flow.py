"""
Live integration test — full outbound carton journey through the conveyor.

Covers:
  SO created → planning allocates stock → released to WCS → carton injected on
  induction belt → carton conveyed to pick station → operator picks → carton
  routed through closer + sorter → arrives on dispatch ramp.

Requires the full stack to be running:
    docker compose up

Run (automatic pick):
    docker exec apcs-api python -m pytest \
        tests/integration/test_outbound_carton_flow.py -v -s

Run (manual pick via GUI — test pauses at the pick station):
    docker exec -e MANUAL_PICK=1 apcs-api python -m pytest \
        tests/integration/test_outbound_carton_flow.py -v -s
    Then go to http://localhost:5173/devices/picking/<station-id> and confirm the pick.
"""
import os
import time

import httpx
import pytest

# Use the env vars already set in the Docker container.
# Override with your own values when running outside Docker.
WMS = os.environ.get("WMS_API_URL", "http://localhost:8000")
SIM = os.environ.get("CONVEYOR_SIMULATOR_URL", "http://localhost:8001")
MANUAL_PICK = os.environ.get("MANUAL_PICK", "").lower() in ("1", "true", "yes")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _wait(condition_fn, *, timeout: int, interval: float = 0.5, label: str) -> object:
    """Poll condition_fn until it returns a truthy value or timeout expires."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = condition_fn()
        if result:
            return result
        time.sleep(interval)
    pytest.fail(f"Timed out after {timeout}s waiting for: {label}")


def _setup_stock(wms: httpx.Client) -> tuple[int, int]:
    """
    Create a fresh product and location, receive 10 units via the inbound API.
    Returns (product_id, location_id).
    """
    ts = int(time.time())

    product = wms.post(
        "/api/wms/inventory/products",
        json={"sku": f"INTEG-SKU-{ts}", "name": f"Integration Product {ts}",
              "uom": "EA", "unit_cost": "5.00"},
    )
    assert product.status_code == 201, product.text
    product_id = product.json()["id"]

    location = wms.post(
        "/api/wms/inventory/locations",
        json={"code": f"INTEG-LOC-{ts}", "zone": "PICK",
              "type": "STORAGE", "is_pickable": True},
    )
    assert location.status_code == 201, location.text
    location_id = location.json()["id"]

    receipt = wms.post(
        "/api/wms/inbound/receipts",
        json={
            "reference": f"INTEG-RCV-{ts}",
            "lines": [{"product_id": product_id, "location_id": location_id,
                        "quantity": 10, "lot_number": ""}],
        },
    )
    assert receipt.status_code == 201, receipt.text
    receipt_id = receipt.json()["id"]

    done = wms.post(f"/api/wms/inbound/receipts/{receipt_id}/complete")
    assert done.status_code == 200, done.text

    print(f"[setup] product={product_id}  location={location_id}  stock=10 units")
    return product_id, location_id


# ---------------------------------------------------------------------------
# Test
# ---------------------------------------------------------------------------

def test_outbound_carton_conveyed_picked_and_sorted():
    wms = httpx.Client(base_url=WMS, timeout=15.0)
    sim = httpx.Client(base_url=SIM, timeout=15.0)

    # ── 1. Ensure stock exists ───────────────────────────────────────────────
    product_id, _ = _setup_stock(wms)
    ts = int(time.time())

    # ── 2. Create outbound order ─────────────────────────────────────────────
    so_resp = wms.post(
        "/api/wms/outbound/sales-orders",
        json={
            "reference": f"INTEG-SO-{ts}",
            "customer": "Conveyor Integration Test",
            "lines": [{"product_id": product_id, "qty_ordered": 1}],
        },
    )
    assert so_resp.status_code == 201, so_resp.text
    so_id = so_resp.json()["id"]
    line_id = so_resp.json()["lines"][0]["id"]
    print(f"\n[step 1] SO {so_id} created (line {line_id})")

    # ── 3. Planning → SO becomes ACTIVE ─────────────────────────────────────
    plan = wms.post("/api/wms/planning/run")
    assert plan.status_code == 200, plan.text

    so = wms.get(f"/api/wms/outbound/sales-orders/{so_id}").json()
    assert so["status"] == "ACTIVE", f"Expected ACTIVE after planning, got {so['status']}"
    print(f"[step 2] Planning done — SO is ACTIVE")

    # ── 4. Release to WCS → carton injected on induction belt ───────────────
    rel = wms.post("/api/wms/planning/release")
    assert rel.status_code == 200, rel.text

    so = wms.get(f"/api/wms/outbound/sales-orders/{so_id}").json()
    assert so["status"] == "PICKING", f"Expected PICKING after release, got {so['status']}"
    print(f"[step 3] Released to WCS — SO is PICKING, carton dispatched to induction belt")

    # ── 5. Carton appears in the conveyor simulator ──────────────────────────
    def find_carton():
        return next(
            (c for c in sim.get("/cartons").json() if c.get("so_id") == so_id), None
        )

    carton = _wait(find_carton, timeout=10, label=f"carton for SO {so_id} in simulator")
    carton_id = carton["id"]
    sscc = carton.get("sscc", "N/A")
    print(f"[step 4] Carton {carton_id} (SSCC {sscc}) on induction belt")

    # ── 6. Carton travels to its pick station ────────────────────────────────
    def carton_waiting():
        c = next((c for c in sim.get("/cartons").json() if c["id"] == carton_id), None)
        return c if c and c["status"] == "waiting_pick" else None

    carton = _wait(carton_waiting, timeout=60, label="carton status=waiting_pick at station")
    station_id = carton["station_id"]
    print(f"[step 5] Carton arrived at {station_id} — waiting for pick")

    # ── 7. WCS task reaches at_dock ──────────────────────────────────────────
    def task_at_dock():
        queue = wms.get(f"/api/wcs/stations/{station_id}/queue").json()
        t = next((t for t in queue.get("tasks", []) if t["order_id"] == so_id), None)
        return t if t and t["status"] == "at_dock" else None

    task = _wait(task_at_dock, timeout=10, label="WCS task at_dock")
    task_id = task["id"]
    print(f"[step 6] WCS task {task_id} is at_dock on {station_id}")

    # ── 8. Operator picks ────────────────────────────────────────────────────
    if MANUAL_PICK:
        print(
            f"\n*** MANUAL PICK MODE ***\n"
            f"    Go to: http://localhost:5173/devices/picking/{station_id}\n"
            f"    Confirm the pick for SO {so_id}, then the test will continue automatically.\n"
        )

        def task_completed():
            queue = wms.get(f"/api/wcs/stations/{station_id}/queue").json()
            t = next((t for t in queue.get("tasks", []) if t["id"] == task_id), None)
            return t if t and t["status"] == "completed" else None

        _wait(task_completed, timeout=300, interval=2.0, label="manual pick: task completed")
        print(f"[step 7] Pick confirmed via GUI — task completed, WCS closing carton")
    else:
        adv = wms.post(f"/api/wcs/stations/{station_id}/tasks/{task_id}/advance")
        assert adv.status_code == 200, adv.text
        assert adv.json()["status"] == "picking"

        comp = wms.post(f"/api/wcs/stations/{station_id}/tasks/{task_id}/complete")
        assert comp.status_code == 200, comp.text
        assert comp.json()["status"] == "completed"
        print(f"[step 7] Pick confirmed — task completed, WCS closing carton")

    # ── 9. Carton travels through closer → sorter → ramp ────────────────────
    def carton_on_ramp():
        c = next((c for c in sim.get("/cartons").json() if c["id"] == carton_id), None)
        return c if c and c["status"] == "on_ramp" else None

    carton = _wait(carton_on_ramp, timeout=60, label="carton status=on_ramp")
    ramp_id = carton["ramp_id"]
    print(f"[step 8] Carton sorted to ramp {ramp_id}")

    # ── 10. Final assertions ─────────────────────────────────────────────────
    # SO is shipped
    so = wms.get(f"/api/wms/outbound/sales-orders/{so_id}").json()
    assert so["status"] == "SHIPPED", f"Expected SHIPPED, got {so['status']}"

    # WCS carton is sorted
    wcs_carton = wms.get(f"/api/wcs/cartons/{carton_id}").json()
    assert wcs_carton["status"] == "sorted", f"Expected sorted, got {wcs_carton['status']}"
    assert wcs_carton["ramp_id"] == ramp_id

    # Ramp holds the carton
    ramp = wms.get(f"/api/wcs/ramps/{ramp_id}").json()
    assert carton_id in ramp["carton_ids"], f"Carton not found on ramp {ramp_id}"

    print(f"[step 9] SO={so['status']}  WCS carton={wcs_carton['status']}  ramp {ramp_id} ✓")
    print(f"\n[PASS] INTEG-SO-{ts} → planned → released → conveyed → picked → sorted → ramp {ramp_id}")
