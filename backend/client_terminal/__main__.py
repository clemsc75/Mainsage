"""python -m client_terminal [--url http://localhost:8000] [--no-browser] [--no-color]

Affiche dans le terminal ce que le backend diffuse (signes, état du geste) et ouvre la caméra (WebRTC,
MediaMTX) dans le navigateur : permet de vérifier le backend sans l'interface web.
"""
import argparse
import asyncio
import sys
import webbrowser
from datetime import datetime, timezone
from functools import partial
from urllib.parse import urlsplit, urlunsplit

import httpx

from app.journal import configurer_journal
from .formatting import format_event, format_status
from .listener import listen


def ws_url(base: str) -> str:
    """Adresse WebSocket (/ws) correspondant à l'adresse HTTP du backend."""
    parts = urlsplit(base)
    scheme = "wss" if parts.scheme == "https" else "ws"
    return urlunsplit((scheme, parts.netloc, "/ws", "", ""))


def open_video(url: str, opener=webbrowser.open, enabled: bool = True) -> bool:
    """Ouvre la page WebRTC de MediaMTX. N'ouvre jamais autre chose que http(s)."""
    if not enabled or urlsplit(url).scheme not in ("http", "https"):
        return False
    opener(url)
    return True


def parse_args(argv=None) -> argparse.Namespace:
    """Lit les options de la ligne de commande."""
    p = argparse.ArgumentParser(prog="client_terminal", description=__doc__.splitlines()[0])
    p.add_argument("--url", default="http://localhost:8000", help="adresse du backend")
    p.add_argument("--no-browser", action="store_true", help="n'ouvre pas la caméra dans le navigateur")
    p.add_argument("--no-color", action="store_true", help="désactive les couleurs")
    return p.parse_args(argv)


def main(argv=None) -> int:
    """Affiche en direct dans le terminal les traductions reçues du backend."""
    configurer_journal("client-terminal")
    args = parse_args(argv)
    color = not args.no_color and sys.stdout.isatty()
    try:
        status = httpx.get(f"{args.url.rstrip('/')}/api/status", timeout=5).raise_for_status().json()
    except httpx.HTTPError as exc:
        print(f"Backend injoignable sur {args.url} : {exc}", file=sys.stderr)
        return 1
    print(format_status(status, color))
    if open_video(status["video_url"], enabled=not args.no_browser):
        print(f"caméra ouverte dans le navigateur : {status['video_url']}")
    render = lambda m: format_event(m, now=datetime.now(timezone.utc), color=color)  # noqa: E731
    try:
        asyncio.run(listen(ws_url(args.url), partial(print, flush=True), render))
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
