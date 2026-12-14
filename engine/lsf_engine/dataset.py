"""Jeu de données : lecture du manifeste d'extraction, préparation, séparation train / test.

Le jeu de test doit venir de signeurs absents de l'entraînement (enregistrements maison),
jamais d'une augmentation d'une vidéo déjà vue.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .pretraitement import normaliser, reduire, reechantillonner
from .vocabulaire import Vocabulaire


@dataclass(frozen=True)
class Exemple:
    x: np.ndarray  # (longueur, 342)
    classe: int
    origine: str
    signeur: str


def preparer(points: np.ndarray, longueur: int) -> np.ndarray:
    """(T, 1662) bruts -> (longueur, 342) réduits, normalisés, ré-échantillonnés."""
    return reechantillonner(normaliser(reduire(points)), longueur)


def charger_exemples(dossier: Path | str, vocabulaire: Vocabulaire, longueur: int) -> list[Exemple]:
    dossier = Path(dossier)
    exemples = []
    for ligne in (dossier / "manifeste.jsonl").read_text(encoding="utf-8").splitlines():
        m = json.loads(ligne)
        if m["signe"] not in vocabulaire.signes:
            continue
        points = np.load(dossier / m["fichier"])["points"]
        exemples.append(
            Exemple(preparer(points, longueur), vocabulaire.index(m["signe"]), m["origine"], m["signeur"])
        )
    return exemples


def separer(exemples: list[Exemple], signeurs_test: set[str]) -> tuple[list[Exemple], list[Exemple]]:
    train = [e for e in exemples if e.signeur not in signeurs_test]
    test = [e for e in exemples if e.signeur in signeurs_test]
    return train, test
