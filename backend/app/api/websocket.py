"""WebSocket API for real-time season simulation events."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

router = APIRouter()


class ConnectionManager:
    """Tracks active WebSocket viewers by season and broadcasts typed events."""

    def __init__(self) -> None:
        self._season_connections: dict[int, set[WebSocket]] = {}

    async def connect(self, websocket: WebSocket, season_id: int) -> None:
        """Accept a client and register it under the requested season id."""
        await websocket.accept()
        self._season_connections.setdefault(season_id, set()).add(websocket)

    def disconnect(self, websocket: WebSocket, season_id: int) -> None:
        """Remove a client from season tracking."""
        connections = self._season_connections.get(season_id)
        if connections is None:
            return
        connections.discard(websocket)
        if not connections:
            self._season_connections.pop(season_id, None)

    async def broadcast(
        self,
        season_id: int,
        event_type: str,
        data: dict[str, Any],
    ) -> None:
        """Broadcast one typed event payload to all viewers of a season."""
        connections = list(self._season_connections.get(season_id, set()))
        if not connections:
            return

        message = {
            "type": event_type,
            "data": data,
            "timestamp": datetime.now(tz=timezone.utc).isoformat(),
        }

        disconnected: list[WebSocket] = []
        for websocket in connections:
            try:
                await websocket.send_json(message)
            except RuntimeError:
                disconnected.append(websocket)
            except Exception:
                disconnected.append(websocket)
        for websocket in disconnected:
            self.disconnect(websocket, season_id)

    async def send_test_message(self, season_id: int) -> None:
        """Send a heartbeat-style test event for UI connectivity checks."""
        await self.broadcast(
            season_id=season_id,
            event_type="simulation_started",
            data={"message": "WebSocket connected"},
        )


@router.websocket("/ws/seasons/{season_id}")
async def season_events_socket(websocket: WebSocket, season_id: int) -> None:
    """Stream simulation events for a season to connected clients."""
    manager: ConnectionManager = websocket.app.state.connection_manager
    await manager.connect(websocket, season_id)
    await manager.send_test_message(season_id)
    try:
        while True:
            # Keep the connection alive and support optional client pings.
            received = await websocket.receive_text()
            if received:
                payload = json.loads(received) if received.strip().startswith("{") else {"message": received}
                await manager.broadcast(season_id, "client_message", payload)
    except WebSocketDisconnect:
        manager.disconnect(websocket, season_id)
    except Exception:
        manager.disconnect(websocket, season_id)


__all__ = ["ConnectionManager", "router"]
