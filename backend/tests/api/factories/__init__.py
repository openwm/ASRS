from .inventory import LocationFactory, ProductFactory, StockItemFactory
from .outbound import SalesOrderFactory, ShipmentFactory, ShipmentLineFactory, SOLineFactory

_ALL = [
    ProductFactory,
    LocationFactory,
    StockItemFactory,
    SalesOrderFactory,
    SOLineFactory,
    ShipmentFactory,
    ShipmentLineFactory,
]


def set_session(session) -> None:
    for f in _ALL:
        f._meta.sqlalchemy_session = session
