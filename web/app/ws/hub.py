"""WebSocket hub for real-time job notifications."""
import asyncio
import json
from typing import Dict, Set

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
import redis.asyncio as redis

from app.core import settings, logger

router = APIRouter(tags=["websocket"])


class ConnectionManager:
    """Manages WebSocket connections and subscriptions."""
    
    def __init__(self):
        # Map: channel -> set of websockets
        self.subscriptions: Dict[str, Set[WebSocket]] = {}
        self._lock = asyncio.Lock()
    
    async def connect(self, websocket: WebSocket) -> None:
        """Accept a new WebSocket connection."""
        await websocket.accept()
    
    async def disconnect(self, websocket: WebSocket) -> None:
        """Remove a WebSocket from all subscriptions."""
        async with self._lock:
            for channel in list(self.subscriptions.keys()):
                self.subscriptions[channel].discard(websocket)
                if not self.subscriptions[channel]:
                    del self.subscriptions[channel]
    
    async def subscribe(self, websocket: WebSocket, channel: str) -> None:
        """Subscribe a WebSocket to a channel."""
        async with self._lock:
            if channel not in self.subscriptions:
                self.subscriptions[channel] = set()
            self.subscriptions[channel].add(websocket)
        logger.info(f"Client subscribed to channel: {channel}")
    
    async def broadcast_to_channel(self, channel: str, message: dict) -> None:
        """Broadcast a message to all subscribers of a channel."""
        async with self._lock:
            subscribers = self.subscriptions.get(channel, set()).copy()
        
        for websocket in subscribers:
            try:
                await websocket.send_json(message)
            except Exception as e:
                logger.error(f"Failed to send message to subscriber: {e}")


manager = ConnectionManager()


async def redis_listener() -> None:
    """Listen to Redis pub/sub and forward events to WebSocket clients."""
    while True:
        try:
            client = redis.from_url(settings.redis_url, decode_responses=True)
            pubsub = client.pubsub()
            await pubsub.subscribe(settings.events_channel)
            
            logger.info(f"Subscribed to Redis channel: {settings.events_channel}")
            
            async for message in pubsub.listen():
                if message["type"] == "message":
                    try:
                        data = json.loads(message["data"])
                        job_id = data.get("job_id")
                        if job_id:
                            channel = f"report:{job_id}"
                            await manager.broadcast_to_channel(channel, data)
                            logger.info(
                                f"Forwarded event to channel {channel}",
                                extra={"job_id": job_id, "action": "event_forwarded"}
                            )
                    except json.JSONDecodeError:
                        logger.error(f"Invalid JSON in Redis message: {message['data']}")
                        
        except Exception as e:
            logger.error(f"Redis listener error: {e}")
            await asyncio.sleep(5)  # Wait before reconnecting


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    """
    WebSocket endpoint for real-time notifications.
    
    Clients send: {"action": "subscribe", "channel": "report:{job_id}"}
    Server sends: {"type": "report.done", "job_id": "...", "status": "...", ...}
    """
    await manager.connect(websocket)
    
    try:
        while True:
            data = await websocket.receive_json()
            
            if data.get("action") == "subscribe":
                channel = data.get("channel")
                if channel:
                    await manager.subscribe(websocket, channel)
                    await websocket.send_json({
                        "type": "subscribed",
                        "channel": channel
                    })
    except WebSocketDisconnect:
        await manager.disconnect(websocket)
        logger.info("WebSocket client disconnected")
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        await manager.disconnect(websocket)
