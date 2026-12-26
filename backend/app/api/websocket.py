"""WebSocket API for real-time season simulation events."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
import time
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

router = APIRouter()
logger = logging.getLogger(__name__)
MAX_CLIENT_MESSAGE_BYTES = 2_048
MIN_CLIENT_MESSAGE_INTERVAL_SECONDS = 0.20


class ConnectionManager:
    """Tracks active WebSocket viewers by season and broadcasts typed events."""

    def __init__(self) -> None:
        self._season_connections: dict[int, set[WebSocket]] = {}

    async def connect(self, websocket: WebSocket, season_id: int) -> None:
        """Accept a client and register it under the requested season id."""
        await websocket.accept()
        self._season_connections.setdefault(season_id, set()).add(websocket)
        logger.info(
            "ws_connected",
            extra={
                "context": {
                    "season_id": season_id,
                    "active_connections": len(self._season_connections.get(season_id, set())),
                }
            },
        )

    def disconnect(self, websocket: WebSocket, season_id: int) -> None:
        """Remove a client from season tracking."""
        connections = self._season_connections.get(season_id)
        if connections is None:
            return
        connections.discard(websocket)
        if not connections:
            self._season_connections.pop(season_id, None)
        logger.info(
            "ws_disconnected",
            extra={
                "context": {
                    "season_id": season_id,
                    "active_connections": len(self._season_connections.get(season_id, set())),
                }
            },
        )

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
        logger.debug(
            "ws_broadcast",
            extra={
                "context": {
                    "season_id": season_id,
                    "event_type": event_type,
                    "connection_count": len(connections) - len(disconnected),
                }
            },
        )

    async def send_connected(self, websocket: WebSocket) -> None:
        """Confirm the connection to the client that just joined."""
        await websocket.send_json(
            {
                "type": "simulation_started",
                "data": {"message": "WebSocket connected"},
                "timestamp": datetime.now(tz=timezone.utc).isoformat(),
            }
        )


@router.websocket("/ws/seasons/{season_id}")
async def season_events_socket(websocket: WebSocket, season_id: int) -> None:
    """Stream simulation events for a season to connected clients."""
    manager: ConnectionManager = websocket.app.state.connection_manager
    await manager.connect(websocket, season_id)
    await manager.send_connected(websocket)
    last_client_message_at = 0.0
    try:
        while True:
            # Keep the connection alive and support lightweight client pings.
            received = await websocket.receive_text()
            if not received:
                continue

            if len(received.encode("utf-8")) > MAX_CLIENT_MESSAGE_BYTES:
                await websocket.send_json(
                    {
                        "type": "client_error",
                        "data": {
                            "reason": "message_too_large",
                            "max_bytes": MAX_CLIENT_MESSAGE_BYTES,
                        },
                        "timestamp": datetime.now(tz=timezone.utc).isoformat(),
                    }
                )
                continue

            now = time.monotonic()
            if now - last_client_message_at < MIN_CLIENT_MESSAGE_INTERVAL_SECONDS:
                await websocket.send_json(
                    {
                        "type": "client_error",
                        "data": {
                            "reason": "rate_limited",
                            "min_interval_seconds": MIN_CLIENT_MESSAGE_INTERVAL_SECONDS,
                        },
                        "timestamp": datetime.now(tz=timezone.utc).isoformat(),
                    }
                )
                continue
            last_client_message_at = now

            if received.strip().startswith("{"):
                try:
                    decoded = json.loads(received)
                except json.JSONDecodeError:
                    payload = {"message": received, "parse_error": "invalid_json"}
                else:
                    payload = decoded if isinstance(decoded, dict) else {"payload": decoded}
            else:
                payload = {"message": received}

            action = str(payload.get("action") or payload.get("type") or "").strip().lower()
            if action in {"ping", "heartbeat"}:
                await websocket.send_json(
                    {
                        "type": "client_ack",
                        "data": {"action": action, "status": "ok"},
                        "timestamp": datetime.now(tz=timezone.utc).isoformat(),
                    }
                )
            else:
                await websocket.send_json(
                    {
                        "type": "client_ack",
                        "data": {
                            "status": "ignored",
                            "reason": "client_messages_are_not_rebroadcast",
                        },
                        "timestamp": datetime.now(tz=timezone.utc).isoformat(),
                    }
                )
    except WebSocketDisconnect:
        manager.disconnect(websocket, season_id)
    except Exception:
        manager.disconnect(websocket, season_id)
        logger.exception(
            "ws_loop_exception",
            extra={"context": {"season_id": season_id}},
        )


__all__ = ["ConnectionManager", "router"]
