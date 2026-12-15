"""Collecteur de logs HTTP : `python -m mainsage_logs.collecteur` (conteneur `logs` du Compose).

POST /logs reçoit des lignes JSON (une par ligne) ; chacune est rangée dans `<dossier>/<source>.jsonl`.
GET /health sert de sonde. Aucune dépendance en dehors de la bibliothèque standard.
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from logging.handlers import RotatingFileHandler
from pathlib import Path

from .journal import MAX_OCTETS_DEFAUT, SAUVEGARDES, _entier, dossier_logs, masquer

log = logging.getLogger("mainsage.collecteur")
CORPS_MAX = 1024 * 1024
_SOURCE_VALIDE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,39}$")
_CHAMPS = ("t", "source", "niveau", "logger", "msg", "exc")


class Rangement:
    """Un fichier tournant par source, ouvert à la demande."""

    def __init__(self, dossier: Path, max_octets: int = MAX_OCTETS_DEFAUT) -> None:
        self._dossier, self._max = dossier, max_octets
        self._fichiers: dict[str, RotatingFileHandler] = {}
        self._verrou = threading.Lock()

    def ecrire(self, entree: dict) -> None:
        source = str(entree.get("source", ""))
        source = source if _SOURCE_VALIDE.match(source) else "inconnue"
        propre = {c: masquer(str(entree[c])) for c in _CHAMPS if c in entree}
        propre["source"] = source
        ligne = json.dumps(propre, ensure_ascii=False)
        with self._verrou:
            h = self._fichiers.get(source)
            if h is None:
                self._dossier.mkdir(parents=True, exist_ok=True)
                h = RotatingFileHandler(self._dossier / f"{source}.jsonl", maxBytes=self._max,
                                        backupCount=SAUVEGARDES, encoding="utf-8")
                h.setFormatter(logging.Formatter("%(message)s"))
                self._fichiers[source] = h
            h.emit(logging.makeLogRecord({"msg": ligne, "levelno": logging.INFO}))


def _gestionnaire(rangement: Rangement):
    class Gestionnaire(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200 if self.path == "/health" else 404)
            self.end_headers()

        def do_POST(self):
            taille = int(self.headers.get("Content-Length") or 0)
            if self.path != "/logs":
                return self._repondre(404)
            if taille > CORPS_MAX:
                return self._repondre(413)
            for brut in self.rfile.read(taille).decode("utf-8", errors="replace").splitlines():
                try:
                    entree = json.loads(brut)
                except ValueError:
                    continue
                if isinstance(entree, dict):
                    rangement.ecrire(entree)
            self._repondre(204)

        def _repondre(self, code: int) -> None:
            self.send_response(code)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *_):
            pass

    return Gestionnaire


def creer_serveur(dossier: Path, port: int = 9880, adresse: str = "0.0.0.0",
                  max_octets: int = MAX_OCTETS_DEFAUT) -> ThreadingHTTPServer:
    rangement = Rangement(dossier, max_octets)
    return ThreadingHTTPServer((adresse, port), _gestionnaire(rangement))


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    dossier = dossier_logs()
    port = _entier(os.environ.get("MAINSAGE_LOG_PORT"), 9880)
    serveur = creer_serveur(dossier, port, max_octets=_entier(os.environ.get("MAINSAGE_LOG_MAX_OCTETS"), MAX_OCTETS_DEFAUT))
    log.info("collecteur à l'écoute sur le port %d, dossier %s", port, dossier)
    try:
        serveur.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
