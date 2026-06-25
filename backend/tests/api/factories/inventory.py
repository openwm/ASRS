from decimal import Decimal

import factory
from factory.alchemy import SQLAlchemyModelFactory

from app.systems.wms.inventory.models import Location, Product, StockItem


class ProductFactory(SQLAlchemyModelFactory):
    class Meta:
        model = Product
        sqlalchemy_session = None
        sqlalchemy_session_persistence = "flush"

    sku = factory.Sequence(lambda n: f"SKU-{n:04d}")
    name = factory.Faker("word")
    uom = "EA"
    unit_cost = Decimal("9.99")


class LocationFactory(SQLAlchemyModelFactory):
    class Meta:
        model = Location
        sqlalchemy_session = None
        sqlalchemy_session_persistence = "flush"

    code = factory.Sequence(lambda n: f"LOC-{n:04d}")
    zone = "PICK"
    type = "STORAGE"
    is_pickable = True


class StockItemFactory(SQLAlchemyModelFactory):
    class Meta:
        model = StockItem
        sqlalchemy_session = None
        sqlalchemy_session_persistence = "flush"

    product = factory.SubFactory(ProductFactory)
    location = factory.SubFactory(LocationFactory)
    quantity = 100
    status = "AVAILABLE"
