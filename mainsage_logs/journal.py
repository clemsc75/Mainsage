"""Configuration partagée des logs : JSON lignes, un fichier par source, rotation, masquage."""
from __future__ import annotations

import json
import logging
import os
import re
import sys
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
    try:
        dossier = dossier_logs(env)
        dossier.mkdir(parents=True, exist_ok=True)
        fichier = dossier / f"{source}.jsonl"
        h = RotatingFileHandler(fichier, maxBytes=_entier(env.get("MAINSAGE_LOG_MAX_OCTETS"), MAX_OCTETS_DEFAUT),
                                backupCount=SAUVEGARDES, encoding="utf-8")
        h.setFormatter(FormatJson(source))
        setattr(h, _MARQUE, True)
        racine.addHandler(h)
    except OSError as e:
        fichier = None
        logging.getLogger(__name__).warning("logs fichier désactivés : %s", e)
    logging.captureWarnings(True)
    _tracer_exceptions_fatales()
    return fichier
