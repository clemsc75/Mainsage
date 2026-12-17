"""Lecture des logs : dernières entrées de toutes les sources, et suivi en continu."""
from __future__ import annotations

import json
from pathlib import Path

_ORDRE = {"DEBUG": 10, "INFO": 20, "WARNING": 30, "ERROR": 40, "CRITICAL": 50}


def _parser(ligne: str) -> dict | None:
    try:
        entree = json.loads(ligne)
    except ValueError:
        return None
    return entree if isinstance(entree, dict) and "t" in entree else None


def _garder(entree: dict, source: str | None, niveau: str | None) -> bool:
    if source and entree.get("source") != source:
        return False
    return not niveau or _ORDRE.get(entree.get("niveau", ""), 0) >= _ORDRE.get(niveau.upper(), 0)


def _fichiers(dossier: Path, source: str | None) -> list[Path]:
    if not dossier.is_dir():
        return []
    return sorted(dossier.glob(f"{source or '*'}.jsonl"))


def lire_dernieres(dossier: Path, n: int | None = None, source: str | None = None,
                   niveau: str | None = None) -> list[dict]:
    """Entrées de tous les fichiers `.jsonl`, triées par date, limitées aux `n` dernières."""
    entrees = []
    for fichier in _fichiers(dossier, source):
        with fichier.open(encoding="utf-8", errors="replace") as f:
            entrees += [e for e in map(_parser, f) if e and _garder(e, source, niveau)]
    entrees.sort(key=lambda e: e["t"])
    return entrees[-n:] if n else entrees


class suivre_lignes:
    """Suit la fin des fichiers : `nouvelles()` rend les entrées arrivées depuis le dernier appel."""

    def __init__(self, dossier: Path, source: str | None = None, niveau: str | None = None) -> None:
        self._dossier, self._source, self._niveau = dossier, source, niveau
        self._positions: dict[Path, int] = {f: f.stat().st_size for f in _fichiers(dossier, source)}

    def nouvelles(self) -> list[dict]:
        entrees = []
        for fichier in _fichiers(self._dossier, self._source):
            taille = fichier.stat().st_size
            debut = self._positions.get(fichier, 0)
            if taille < debut:  # rotation : le fichier a été recréé
                debut = 0
            self._positions[fichier] = taille
            if taille == debut:
                continue
            with fichier.open("rb") as f:
                f.seek(debut)
                texte = f.read(taille - debut).decode("utf-8", errors="replace")
            entrees += [e for e in map(_parser, texte.splitlines()) if e and _garder(e, self._source, self._niveau)]
        return sorted(entrees, key=lambda e: e["t"])


def formater(entree: dict) -> str:
    ligne = f'{entree["t"]} {entree.get("niveau", "?"):<8} [{entree.get("source", "?")}] {entree.get("logger", "")}: {entree.get("msg", "")}'
    return ligne + ("\n" + entree["exc"] if entree.get("exc") else "")
