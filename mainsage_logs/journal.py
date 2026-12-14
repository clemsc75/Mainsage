"""Configuration partagée des logs : JSON lignes, un fichier par source, rotation, masquage."""
from __future__ import annotations

import json
import logging
import os
import queue
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Mapping

NOM_DOSSIER = "mainsage-logs"
MAX_OCTETS_DEFAUT = 5_000_000
SAUVEGARDES = 3
_MARQUE = "_mainsage_logs"

# user:motdepasse@ dans une URL (rtsp, http, ...), puis couples clé=valeur ou "clé": "valeur" sensibles.
_RE_URL = re.compile(r"([a-zA-Z][a-zA-Z0-9+.\-]*://)[^/\s@]+@")
_RE_CLE = re.compile(
    r"""(?ix)(["']?(?:pass(?:word|wd)?|mdp|secret|token|api[_-]?key)["']?\s*[:=]\s*)(["']?)[^\s"',;&}]+""")
_RE_BEARER = re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=\-]+")


def masquer(texte: str) -> str:
    """Retire identifiants d'URL, mots de passe, clés et jetons d'un texte."""
    texte = _RE_URL.sub(r"\1***@", texte)
    texte = _RE_CLE.sub(r"\1\2***", texte)
    return _RE_BEARER.sub(r"\1 ***", texte)


def dossier_logs(env: Mapping[str, str] | None = None) -> Path:
    """MAINSAGE_LOG_DIR, sinon `mainsage-logs/` à côté du dépôt (commun à tous les worktrees)."""
    env = os.environ if env is None else env
    if env.get("MAINSAGE_LOG_DIR"):
        return Path(env["MAINSAGE_LOG_DIR"]).expanduser()
    return Path(__file__).resolve().parents[2] / NOM_DOSSIER


class FormatJson(logging.Formatter):
    def __init__(self, source: str) -> None:
        super().__init__()
        self._source = source

    def format(self, record: logging.LogRecord) -> str:
        t = datetime.fromtimestamp(record.created, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
        entree = {"t": t, "source": self._source, "niveau": record.levelname,
                  "logger": record.name, "msg": masquer(record.getMessage())}
        if record.exc_info:
            entree["exc"] = masquer(self.formatException(record.exc_info))
        return json.dumps(entree, ensure_ascii=False)


class _FormatConsole(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        ligne = f"{self.formatTime(record, '%H:%M:%S')} {record.levelname} {record.name} {masquer(record.getMessage())}"
        if record.exc_info:
            ligne += "\n" + masquer(self.formatException(record.exc_info))
        return ligne


class EnvoiCollecteur(logging.Handler):
    """Envoie les lignes JSON au collecteur HTTP par lots ; en cas d'échec, les écrit dans le fichier local.

    Après un échec, le collecteur n'est plus essayé pendant PAUSE_ECHEC_S secondes (le programme n'est jamais ralenti).
    """

    PAUSE_ECHEC_S = 15.0
    DELAI_S = 1.0

    def __init__(self, url: str, secours: logging.Handler | None, source: str) -> None:
        super().__init__()
        self.url, self._secours = url, secours
        self.setFormatter(FormatJson(source))
        self._file: queue.Queue = queue.Queue(maxsize=10_000)
        self._pause_jusqua = 0.0
        self._ouvrier = threading.Thread(target=self._boucle, name="mainsage-logs", daemon=True)
        self._ouvrier.start()
        _ENVOIS.append(self)

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self._file.put_nowait((record, self.format(record)))
        except queue.Full:
            pass  # file saturée : on préfère perdre une ligne que bloquer le programme

    def _boucle(self) -> None:
        while True:
            lot = [self._file.get()]
            while len(lot) < 200:
                try:
                    lot.append(self._file.get_nowait())
                except queue.Empty:
                    break
            self._expedier(lot)
            for _ in lot:
                self._file.task_done()

    def _expedier(self, lot: list) -> None:
        if time.monotonic() >= self._pause_jusqua:
            corps = "\n".join(ligne for _, ligne in lot).encode("utf-8")
            requete = urllib.request.Request(self.url, data=corps, method="POST",
                                             headers={"Content-Type": "application/x-ndjson"})
            try:
                with urllib.request.urlopen(requete, timeout=self.DELAI_S):
                    return
            except (OSError, urllib.error.URLError):  # collecteur absent, lent ou en erreur
                self._pause_jusqua = time.monotonic() + self.PAUSE_ECHEC_S
        if self._secours is not None:
            for record, _ in lot:
                self._secours.emit(record)

    def vider(self) -> None:
        self._file.join()

    def close(self) -> None:
        if self in _ENVOIS:
            _ENVOIS.remove(self)
        super().close()


_ENVOIS: list[EnvoiCollecteur] = []


def vider_envois() -> None:
    """Attend que tous les envois en attente soient partis (tests, fin de programme)."""
    for e in _ENVOIS:
        e.vider()


def _tracer_exceptions_fatales() -> None:
    """Écrit dans les logs une exception qui termine le programme, sans changer son comportement."""
    precedent = sys.excepthook
    if getattr(precedent, _MARQUE, False):
        return

    def crochet(type_, valeur, trace):
        if not issubclass(type_, KeyboardInterrupt):
            logging.getLogger("mainsage.fatal").critical("exception non rattrapée", exc_info=(type_, valeur, trace))
        precedent(type_, valeur, trace)

    setattr(crochet, _MARQUE, True)
    sys.excepthook = crochet


def _entier(valeur: str | None, defaut: int) -> int:
    try:
        return int(valeur) if valeur else defaut
    except ValueError:
        return defaut


def configurer(source: str, *, niveau: str | int | None = None, env: Mapping[str, str] | None = None,
               console: bool = True) -> Path | None:
    """Branche le logger racine sur `<dossier>/<source>.jsonl` (+ console). Idempotent.

    Retourne le fichier écrit, ou None si le dossier n'est pas utilisable (la console reste active).
    """
    env = os.environ if env is None else env
    racine = logging.getLogger()
    for h in racine.handlers[:]:
        if getattr(h, _MARQUE, False):
            racine.removeHandler(h)
            h.close()
    racine.setLevel(niveau or env.get("MAINSAGE_LOG_LEVEL") or logging.INFO)
    if console:
        h = logging.StreamHandler(sys.stderr)
        h.setFormatter(_FormatConsole())
        setattr(h, _MARQUE, True)
        racine.addHandler(h)
    fichier = None
    secours = None
    try:
        dossier = dossier_logs(env)
        dossier.mkdir(parents=True, exist_ok=True)
        fichier = dossier / f"{source}.jsonl"
        secours = RotatingFileHandler(fichier, maxBytes=_entier(env.get("MAINSAGE_LOG_MAX_OCTETS"), MAX_OCTETS_DEFAUT),
                                      backupCount=SAUVEGARDES, encoding="utf-8", delay=True)
        secours.setFormatter(FormatJson(source))
    except OSError as e:
        fichier = None
        logging.getLogger(__name__).warning("logs fichier désactivés : %s", e)
    url = env.get("MAINSAGE_LOG_URL")
    sortie = EnvoiCollecteur(url, secours, source) if url else secours
    if sortie is not None:
        setattr(sortie, _MARQUE, True)
        racine.addHandler(sortie)
    logging.captureWarnings(True)
    _tracer_exceptions_fatales()
    return fichier
