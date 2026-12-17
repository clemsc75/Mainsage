"""Diffusion WebSocket vers les interfaces connectées (BCK-03)."""
import asyncio
import logging

from fastapi import WebSocket

log = logging.getLogger("mainsage.hub")


class Hub:
    def __init__(self):
        self._clients: set[WebSocket] = set()

    @property
    def count(self) -> int:
        return len(self._clients)

    def add(self, ws: WebSocket) -> None:
        self._clients.add(ws)

    def discard(self, ws: WebSocket) -> None:
        self._clients.discard(ws)

    async def broadcast(self, type_: str, data) -> None:
        payload = {"type": type_, "data": data.model_dump(mode="json") if hasattr(data, "model_dump") else data}
        clients = list(self._clients)
        results = await asyncio.gather(*(ws.send_json(payload) for ws in clients), return_exceptions=True)
        for ws, res in zip(clients, results):
            if isinstance(res, Exception):  # client parti : on l'oublie, les autres reçoivent quand même
                log.info("Client WebSocket retiré (%s)", type(res).__name__)
                self._clients.discard(ws)
