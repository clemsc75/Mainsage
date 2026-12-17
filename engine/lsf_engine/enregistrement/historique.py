"""Historique des exemples d'un signeur : liste, revoir, supprimer (clip, métadonnées et points clés)."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .nettoyage import supprimer_points
from .session import SessionEnregistrement

SEUIL_IMAGES = 15  # moins d'images que cela sur 3 s : flux de l'acquisition trop clairsemé, clip inutilisable
SEUIL_FPS = 5.0


@dataclass(frozen=True)
class Exemple:
    """Un clip déjà enregistré, avec son signe, son signeur, sa consigne et ses mesures."""
    signe: str
    signeur: str
    chemin: Path
    consigne: str
    date: str
    nb_images: int
    fps: float


def _lignes(racine: Path) -> list[dict]:
    fichier = racine / "meta.jsonl"
    if not fichier.exists():
        return []
    return [json.loads(l) for l in fichier.read_text(encoding="utf-8").splitlines() if l.strip()]


def lister_exemples(racine: Path | str, signeur: str) -> list[Exemple]:
    """Liste les exemples déjà enregistrés par un signeur."""
    racine = Path(racine)
    exemples = [
        Exemple(m["signe"], m["signeur"], racine / m["fichier"], m.get("consigne", "?"), m.get("date", ""),
                int(m.get("nb_images", 0)), float(m.get("fps", 0.0)))
        for m in _lignes(racine) if m["signeur"] == signeur
    ]
    return sorted(exemples, key=lambda e: e.date)


def suspect(exemple: Exemple) -> bool:
    """Vrai si le clip est douteux : trop court ou cadence trop basse."""
    return exemple.nb_images < SEUIL_IMAGES or exemple.fps < SEUIL_FPS


def signeurs_existants(racine: Path | str) -> dict[str, int]:
    """Code de chaque signeur ayant des exemples, avec leur nombre."""
    n: dict[str, int] = {}
    for m in _lignes(Path(racine)):
        n[m["signeur"]] = n.get(m["signeur"], 0) + 1
    return dict(sorted(n.items()))


def prochain_code_signeur(racine: Path | str) -> str:
    """Prochain code anonyme libre (s01, s02, ...)."""
    numeros = [int(m.group(1)) for code in signeurs_existants(racine) if (m := re.fullmatch(r"s(\d+)", code))]
    return f"s{max(numeros, default=0) + 1:02d}"


def _afficher(exemples: list[Exemple], sortie: Callable[[str], None]) -> None:
    if not exemples:
        sortie("Aucun exemple enregistré pour ce signeur.")
        return
    sortie("\n  n°  mot                  consigne   date                 images  i/s")
    for i, e in enumerate(exemples, 1):
        alerte = "  ⚠ trop peu d'images" if suspect(e) else ""
        sortie(f"{i:4d}  {e.signe:<20} {e.consigne:<10} {e.date[:19]:<20} {e.nb_images:5d} {e.fps:5.1f}{alerte}")


def parcourir(session: SessionEnregistrement, points: Path | None, saisie: Callable[[str], str],
              sortie: Callable[[str], None], revoir: Callable[[Path], None]) -> None:
    """Boucle interactive : choisir un exemple par son numéro, puis v (revoir), x (supprimer) ou Entrée."""
    while True:
        exemples = lister_exemples(session.racine, session.signeur_id)
        _afficher(exemples, sortie)
        reponse = saisie("Numéro d'un exemple (Entrée pour revenir au menu) : ").strip()
        if not reponse:
            return
        if not (reponse.isdigit() and 1 <= int(reponse) <= len(exemples)):
            sortie("Numéro invalide.")
            continue
        exemple = exemples[int(reponse) - 1]
        action = saisie("v = revoir, x = supprimer, Entrée = retour : ").strip().lower()
        if action == "v":
            revoir(exemple.chemin)
        elif action == "x":
            if saisie(f"Supprimer définitivement {exemple.signe} {exemple.chemin.name} ? [o/N] ").strip().lower() == "o":
                session.supprimer(exemple.chemin)
                if points:
                    supprimer_points(points, exemple.signe, exemple.signeur, exemple.chemin)
                sortie("Supprimé.")
