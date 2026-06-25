import factory
from factory.alchemy import SQLAlchemyModelFactory

from app.systems.wms.outbound.models import SalesOrder, Shipment, ShipmentLine, SOLine

from .inventory import LocationFactory, ProductFactory


class SalesOrderFactory(SQLAlchemyModelFactory):
    class Meta:
        model = SalesOrder
        sqlalchemy_session = None
        sqlalchemy_session_persistence = "flush"

    reference = factory.Sequence(lambda n: f"SO-{n:04d}")
    customer = factory.Faker("company")
    status = "NEW"


class SOLineFactory(SQLAlchemyModelFactory):
    class Meta:
        model = SOLine
        sqlalchemy_session = None
        sqlalchemy_session_persistence = "flush"

    so = factory.SubFactory(SalesOrderFactory)
    product_id = factory.LazyFunction(lambda: ProductFactory().id)
    qty_ordered = 5


class ShipmentFactory(SQLAlchemyModelFactory):
    class Meta:
        model = Shipment
        sqlalchemy_session = None
        sqlalchemy_session_persistence = "flush"

    reference = factory.Sequence(lambda n: f"SHP-{n:04d}")
    so_id = factory.LazyFunction(lambda: SalesOrderFactory().id)
    status = "DRAFT"
    carrier = "FedEx"


class ShipmentLineFactory(SQLAlchemyModelFactory):
    class Meta:
        model = ShipmentLine
        sqlalchemy_session = None
        sqlalchemy_session_persistence = "flush"

    shipment = factory.SubFactory(ShipmentFactory)
    product_id = factory.LazyFunction(lambda: ProductFactory().id)
    location_id = factory.LazyFunction(lambda: LocationFactory().id)
    quantity = 5
