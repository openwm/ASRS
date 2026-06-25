"""
Outbound integration tests — sales orders, shipments, ship action.

All tests use the in-process ASGI client and roll back after each test;
no data persists between runs.
"""
import pytest

from tests.api.factories.inventory import LocationFactory, ProductFactory, StockItemFactory
from tests.api.factories.outbound import SalesOrderFactory, ShipmentFactory, ShipmentLineFactory


# ---------------------------------------------------------------------------
# Sales order endpoints
# ---------------------------------------------------------------------------

async def test_create_sales_order(client):
    product = ProductFactory()

    resp = await client.post(
        "/api/wms/outbound/sales-orders",
        json={
            "reference": "SO-TEST-001",
            "customer": "Acme Corp",
            "lines": [{"product_id": product.id, "qty_ordered": 3}],
        },
    )

    assert resp.status_code == 201
    body = resp.json()
    assert body["reference"] == "SO-TEST-001"
    assert body["customer"] == "Acme Corp"
    assert body["status"] == "NEW"
    assert len(body["lines"]) == 1
    assert body["lines"][0]["qty_ordered"] == 3
    assert body["lines"][0]["qty_picked"] == 0
    assert body["lines"][0]["qty_shipped"] == 0


async def test_create_sales_order_duplicate_reference(client):
    product = ProductFactory()
    SalesOrderFactory(reference="SO-DUP-001")

    resp = await client.post(
        "/api/wms/outbound/sales-orders",
        json={
            "reference": "SO-DUP-001",
            "customer": "Another Corp",
            "lines": [{"product_id": product.id, "qty_ordered": 1}],
        },
    )

    assert resp.status_code == 409


async def test_get_sales_order(client):
    product = ProductFactory()
    so = SalesOrderFactory(reference="SO-GET-001")
    # SOLine must reference the flushed SO id
    from tests.api.factories.outbound import SOLineFactory
    SOLineFactory(so=so, product_id=product.id, qty_ordered=2)

    resp = await client.get(f"/api/wms/outbound/sales-orders/{so.id}")

    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] == so.id
    assert body["reference"] == "SO-GET-001"
    assert len(body["lines"]) == 1


async def test_get_sales_order_not_found(client):
    resp = await client.get("/api/wms/outbound/sales-orders/99999")
    assert resp.status_code == 404


async def test_list_sales_orders_includes_created(client):
    SalesOrderFactory(reference="SO-LIST-001")
    SalesOrderFactory(reference="SO-LIST-002")

    resp = await client.get("/api/wms/outbound/sales-orders")

    assert resp.status_code == 200
    refs = [o["reference"] for o in resp.json()]
    assert "SO-LIST-001" in refs
    assert "SO-LIST-002" in refs


async def test_list_sales_orders_filter_by_status(client):
    SalesOrderFactory(reference="SO-FILT-NEW", status="NEW")
    SalesOrderFactory(reference="SO-FILT-SHIPPED", status="SHIPPED")

    resp = await client.get("/api/wms/outbound/sales-orders?status_filter=NEW")

    assert resp.status_code == 200
    statuses = {o["status"] for o in resp.json()}
    assert statuses == {"NEW"}


# ---------------------------------------------------------------------------
# Shipment endpoints
# ---------------------------------------------------------------------------

async def test_create_shipment_with_carrier(client):
    product = ProductFactory()
    location = LocationFactory()
    so = SalesOrderFactory()
    from tests.api.factories.outbound import SOLineFactory
    line = SOLineFactory(so=so, product_id=product.id)

    resp = await client.post(
        "/api/wms/outbound/shipments",
        json={
            "reference": "SHP-TEST-001",
            "so_id": so.id,
            "carrier": "FedEx",
            "lines": [
                {
                    "so_line_id": line.id,
                    "product_id": product.id,
                    "location_id": location.id,
                    "quantity": 2,
                }
            ],
        },
    )

    assert resp.status_code == 201
    body = resp.json()
    assert body["carrier"] == "FedEx"
    assert body["status"] == "DRAFT"
    assert body["so_id"] == so.id
    assert len(body["lines"]) == 1


async def test_create_shipment_unknown_so(client):
    product = ProductFactory()
    location = LocationFactory()

    resp = await client.post(
        "/api/wms/outbound/shipments",
        json={
            "reference": "SHP-NOSO-001",
            "so_id": 99999,
            "lines": [
                {
                    "product_id": product.id,
                    "location_id": location.id,
                    "quantity": 1,
                }
            ],
        },
    )

    assert resp.status_code == 404


async def test_create_shipment_duplicate_reference(client):
    so = SalesOrderFactory()
    product = ProductFactory()
    location = LocationFactory()
    ShipmentFactory(reference="SHP-DUP-001", so_id=so.id)

    resp = await client.post(
        "/api/wms/outbound/shipments",
        json={
            "reference": "SHP-DUP-001",
            "so_id": so.id,
            "lines": [
                {
                    "product_id": product.id,
                    "location_id": location.id,
                    "quantity": 1,
                }
            ],
        },
    )

    assert resp.status_code == 409


async def test_get_shipment(client):
    so = SalesOrderFactory()
    shipment = ShipmentFactory(so_id=so.id, reference="SHP-GET-001")

    resp = await client.get(f"/api/wms/outbound/shipments/{shipment.id}")

    assert resp.status_code == 200
    assert resp.json()["reference"] == "SHP-GET-001"


async def test_list_shipments_filter_by_so(client):
    so_a = SalesOrderFactory()
    so_b = SalesOrderFactory()
    ShipmentFactory(so_id=so_a.id, reference="SHP-A-001")
    ShipmentFactory(so_id=so_b.id, reference="SHP-B-001")

    resp = await client.get(f"/api/wms/outbound/shipments?so_id={so_a.id}")

    assert resp.status_code == 200
    body = resp.json()
    assert all(s["so_id"] == so_a.id for s in body)
    refs = [s["reference"] for s in body]
    assert "SHP-A-001" in refs
    assert "SHP-B-001" not in refs


# ---------------------------------------------------------------------------
# Ship action
# ---------------------------------------------------------------------------

async def test_ship_updates_so_status_to_shipped(client):
    """Full ship path: stock in place → create shipment → POST /ship → SO=SHIPPED."""
    product = ProductFactory()
    location = LocationFactory()
    # Put stock at the location so ship() can deduct it
    StockItemFactory(product=product, location=location, quantity=50)

    so = SalesOrderFactory()
    from tests.api.factories.outbound import SOLineFactory
    so_line = SOLineFactory(so=so, product_id=product.id, qty_ordered=5)

    # Create a shipment manually (bypass planning for this unit test)
    resp = await client.post(
        "/api/wms/outbound/shipments",
        json={
            "reference": "SHP-SHIP-001",
            "so_id": so.id,
            "carrier": "DHL",
            "lines": [
                {
                    "so_line_id": so_line.id,
                    "product_id": product.id,
                    "location_id": location.id,
                    "quantity": 5,
                }
            ],
        },
    )
    assert resp.status_code == 201
    shipment_id = resp.json()["id"]

    ship_resp = await client.post(f"/api/wms/outbound/shipments/{shipment_id}/ship")

    assert ship_resp.status_code == 200
    shipped = ship_resp.json()
    assert shipped["status"] == "SHIPPED"
    assert shipped["shipped_at"] is not None

    # SO should now be SHIPPED (all lines fully shipped)
    so_resp = await client.get(f"/api/wms/outbound/sales-orders/{so.id}")
    assert so_resp.json()["status"] == "SHIPPED"


async def test_ship_reduces_stock(client, db_session):
    """ship() must apply a PICK movement — stock quantity must decrease."""
    from app.systems.wms.inventory.models import StockItem

    product = ProductFactory()
    location = LocationFactory()
    stock = StockItemFactory(product=product, location=location, quantity=20)
    stock_id = stock.id

    so = SalesOrderFactory()
    from tests.api.factories.outbound import SOLineFactory
    so_line = SOLineFactory(so=so, product_id=product.id, qty_ordered=7)

    create_resp = await client.post(
        "/api/wms/outbound/shipments",
        json={
            "reference": "SHP-STOCK-001",
            "so_id": so.id,
            "lines": [
                {
                    "so_line_id": so_line.id,
                    "product_id": product.id,
                    "location_id": location.id,
                    "quantity": 7,
                }
            ],
        },
    )
    shipment_id = create_resp.json()["id"]

    await client.post(f"/api/wms/outbound/shipments/{shipment_id}/ship")

    db_session.expire_all()
    updated = db_session.get(StockItem, stock_id)
    assert updated.quantity == 13  # 20 - 7


async def test_ship_already_shipped_returns_400(client):
    product = ProductFactory()
    location = LocationFactory()
    StockItemFactory(product=product, location=location, quantity=10)

    so = SalesOrderFactory()
    from tests.api.factories.outbound import SOLineFactory
    so_line = SOLineFactory(so=so, product_id=product.id, qty_ordered=2)

    create_resp = await client.post(
        "/api/wms/outbound/shipments",
        json={
            "reference": "SHP-DSHIP-001",
            "so_id": so.id,
            "lines": [
                {
                    "so_line_id": so_line.id,
                    "product_id": product.id,
                    "location_id": location.id,
                    "quantity": 2,
                }
            ],
        },
    )
    shipment_id = create_resp.json()["id"]

    await client.post(f"/api/wms/outbound/shipments/{shipment_id}/ship")
    second = await client.post(f"/api/wms/outbound/shipments/{shipment_id}/ship")

    assert second.status_code == 400


async def test_ship_insufficient_stock_returns_400(client):
    product = ProductFactory()
    location = LocationFactory()
    StockItemFactory(product=product, location=location, quantity=1)  # only 1 in stock

    so = SalesOrderFactory()
    from tests.api.factories.outbound import SOLineFactory
    so_line = SOLineFactory(so=so, product_id=product.id, qty_ordered=10)

    create_resp = await client.post(
        "/api/wms/outbound/shipments",
        json={
            "reference": "SHP-NOSTOCK-001",
            "so_id": so.id,
            "lines": [
                {
                    "so_line_id": so_line.id,
                    "product_id": product.id,
                    "location_id": location.id,
                    "quantity": 10,  # more than available
                }
            ],
        },
    )
    shipment_id = create_resp.json()["id"]

    resp = await client.post(f"/api/wms/outbound/shipments/{shipment_id}/ship")

    assert resp.status_code == 400


# ---------------------------------------------------------------------------
# SO line picked-qty update
# ---------------------------------------------------------------------------

async def test_update_line_picked_qty(client):
    product = ProductFactory()
    so = SalesOrderFactory(status="ACTIVE")
    from tests.api.factories.outbound import SOLineFactory
    line = SOLineFactory(so=so, product_id=product.id, qty_ordered=10)

    resp = await client.patch(
        f"/api/wms/outbound/sales-orders/{so.id}/lines/{line.id}",
        json={"picked_qty": 4},
    )

    assert resp.status_code == 200
    body = resp.json()
    assert body["qty_picked"] == 4


async def test_update_line_picked_qty_wrong_status(client):
    """Only ACTIVE/PICKING orders accept picks."""
    product = ProductFactory()
    so = SalesOrderFactory(status="DRAFT")
    from tests.api.factories.outbound import SOLineFactory
    line = SOLineFactory(so=so, product_id=product.id, qty_ordered=5)

    resp = await client.patch(
        f"/api/wms/outbound/sales-orders/{so.id}/lines/{line.id}",
        json={"picked_qty": 1},
    )

    assert resp.status_code == 400
