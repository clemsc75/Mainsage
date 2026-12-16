"""Diffusion WebSocket vers les interfaces connectées (BCK-03)."""
import asyncio
import logging

from fastapi import WebSocket

log = logging.getLogger("mainsage.hub")


class Hub:
    """Ensemble des clients WebSocket connectés, avec diffusion des messages."""
    def __init__(self):
        self._clients: set[WebSocket] = set()

    @property
    def count(self) -> int:
        """Nombre de clients connectés."""
        return len(self._clients)

    def add(self, ws: WebSocket) -> None:
        """Ajoute un client."""
        self._clients.add(ws)

    def discard(self, ws: WebSocket) -> None:
        """Retire un client."""
        self._clients.discard(ws)

    async def broadcast(self, type_: str, data) -> None:
        """Envoie un message {type, data} à tous les clients ; ceux qui sont partis sont retirés."""
        payload = {"type": type_, "data": data.model_dump(mode="json") if hasattr(data, "model_dump") else data}
        clients = list(self._clients)
        results = await asyncio.gather(*(ws.send_json(payload) for ws in clients), return_exceptions=True)
        for ws, res in zip(clients, results):
            if isinstance(res, Exception):  # client parti : on l'oublie, les autres reçoivent quand même
                log.info("Client WebSocket retiré (%s)", type(res).__name__)
                self._clients.discard(ws)
