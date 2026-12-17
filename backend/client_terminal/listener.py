"""Écoute du WebSocket avec reconnexion automatique."""
import asyncio
import json
import logging
from typing import Callable

import websockets

log = logging.getLogger("mainsage.client")
MAX_PAUSE_S = 10.0


async def listen(url: str, out: Callable[[str], None], render: Callable[[dict], str | None],
                 connect=websockets.connect, sleep=asyncio.sleep) -> None:
    """Affiche chaque message via `render` ; se reconnecte (pause croissante, bornée) tant qu'on ne l'annule pas."""
    pause = 1.0
    while True:
        try:
            async with connect(url) as ws:
                out(f"connecté à {url}")
                pause = 1.0
                async for raw in ws:
                    try:
                        msg = json.loads(raw)
                    except json.JSONDecodeError:
                        log.warning("Message non JSON ignoré")
                        continue
                    line = render(msg)
                    if line:
                        out(line)
        except (OSError, websockets.WebSocketException) as exc:
            out(f"connexion perdue ({type(exc).__name__}), nouvelle tentative dans {pause:.0f} s")
        await sleep(pause)
        pause = min(pause * 2, MAX_PAUSE_S)
