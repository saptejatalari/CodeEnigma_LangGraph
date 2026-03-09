"""SSE (Server-Sent Events) broadcasting for real-time dashboard updates."""

from __future__ import annotations

import asyncio
import json
import logging
from fastapi import APIRouter, Request
from sse_starlette.sse import EventSourceResponse

logger = logging.getLogger(__name__)

sse_router = APIRouter()

# Each connected SSE client gets its own asyncio.Queue
_clients: list[asyncio.Queue] = []

# Replay buffer: last N events for new clients
_replay_buffer: list[dict] = []
_REPLAY_MAX = 50


async def broadcast(event: str, data: dict):
    """Push an SSE event to all connected clients."""
    msg = {"event": event, "data": json.dumps(data)}

    # Add to replay buffer
    _replay_buffer.append(msg)
    if len(_replay_buffer) > _REPLAY_MAX:
        _replay_buffer.pop(0)

    # Push to all client queues
    dead: list[asyncio.Queue] = []
    for q in _clients:
        try:
            q.put_nowait(msg)
        except asyncio.QueueFull:
            dead.append(q)

    for q in dead:
        _clients.remove(q)


async def _event_generator(request: Request, queue: asyncio.Queue):
    """Yields SSE events for one client from its personal queue."""
    try:
        # Replay recent events for late-joining clients
        for msg in _replay_buffer:
            yield msg

        while True:
            if await request.is_disconnected():
                break
            try:
                msg = await asyncio.wait_for(queue.get(), timeout=15.0)
                yield msg
            except asyncio.TimeoutError:
                # Send keepalive ping
                yield {"event": "ping", "data": ""}
    except asyncio.CancelledError:
        pass
    finally:
        if queue in _clients:
            _clients.remove(queue)


@sse_router.get("/events")
async def events(request: Request):
    """SSE endpoint — streams real-time events to the dashboard."""
    queue: asyncio.Queue = asyncio.Queue(maxsize=256)
    _clients.append(queue)
    return EventSourceResponse(_event_generator(request, queue))
