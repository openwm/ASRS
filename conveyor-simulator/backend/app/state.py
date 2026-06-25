from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from starlette.websockets import WebSocket
    from .models import ConveyorCarton

cartons: dict[str, "ConveyorCarton"] = {}
ws_clients: set["WebSocket"] = set()
