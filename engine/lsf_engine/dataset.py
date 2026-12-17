"""Jeu de données : lecture du manifeste d'extraction, préparation, séparation train / test.

Le jeu de test doit venir de vrais enregistrements, jamais d'une augmentation d'une vidéo déjà vue
ni d'un signeur synthétique (voir `synthese`) : `separer` le refuse et retire de l'entraînement
tout clip synthétique issu d'un clip ou d'un signeur réservé au test.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .errors import ConfigurationError
from .pretraitement import normaliser, reduire, reechantillonner
from .vocabulaire import Vocabulaire

log = logging.getLogger(__name__)
PREFIXE_SYNTHETIQUE = "synth"


@dataclass(frozen=True)
class Exemple:
    """Un clip d'entraînement : séquence de points clés, classe, origine, signeur et indicateur synthétique."""
    x: np.ndarray  # (longueur, 342)
    classe: int
    origine: str
    signeur: str
    fichier: str = ""
    synthetique: bool = False
    source: str = ""  # clip réel d'origine (synthétique seulement)
    source_signeur: str = ""


def est_signeur_synthetique(code: str) -> bool:
    """Vrai si le code de signeur désigne un signeur synthétique."""
    return code.startswith(PREFIXE_SYNTHETIQUE)


def preparer(points: np.ndarray, longueur: int) -> np.ndarray:
    """(T, 1662) bruts -> (longueur, 342) réduits, normalisés, ré-échantillonnés."""
    return reechantillonner(normaliser(reduire(points)), longueur)


def charger_exemples(dossier: Path | str, vocabulaire: Vocabulaire, longueur: int) -> list[Exemple]:
    """Charge les exemples du manifeste d'un dossier de points clés, limités au vocabulaire et ramenés à la longueur voulue."""
    dossier = Path(dossier)
    exemples = []
    for ligne in (dossier / "manifeste.jsonl").read_text(encoding="utf-8").splitlines():
        m = json.loads(ligne)
        if m["signe"] not in vocabulaire.signes:
            continue
        points = np.load(dossier / m["fichier"])["points"]
        exemples.append(
            Exemple(
                preparer(points, longueur),
                vocabulaire.index(m["signe"]),
                m["origine"],
                m["signeur"],
                m["fichier"],
                bool(m.get("synthetique", False)),
                m.get("source", ""),
                m.get("source_signeur", ""),
            )
        )
    return exemples


def choisir_clips_test(exemples: list[Exemple], par_mot: int) -> frozenset[str]:
    """Les `par_mot` derniers vrais clips de chaque signe (ordre des noms de fichier) pour le test."""
    par_classe: dict[int, list[str]] = {}
    for e in exemples:
        if not e.synthetique:
            par_classe.setdefault(e.classe, []).append(e.fichier)
    choisis: set[str] = set()
    for classe, fichiers in par_classe.items():
        if len(fichiers) <= par_mot:
            raise ConfigurationError(
                f"Signe {classe} : {len(fichiers)} vrais clips seulement, impossible d'en réserver {par_mot} au test."
            )
        choisis.update(sorted(fichiers)[-par_mot:])
    return frozenset(choisis)


def separer(
    exemples: list[Exemple], signeurs_test: set[str], clips_test: frozenset[str] = frozenset()
) -> tuple[list[Exemple], list[Exemple]]:
    """Test = vrais clips des signeurs de test ou clips réservés ; jamais de synthétique dans le test.

    Les clips synthétiques issus du test sont retirés de l'entraînement (pas de fuite).
    """
    interdits = {c for c in signeurs_test if est_signeur_synthetique(c)}
    if interdits:
        raise ConfigurationError(f"Un signeur synthétique ne peut pas servir au test : {sorted(interdits)}.")
    test = [e for e in exemples if not e.synthetique and (e.signeur in signeurs_test or e.fichier in clips_test)]
    fichiers_test = {e.fichier for e in test if e.fichier}
    ids_test = {id(e) for e in test}
    train, fuites = [], 0
    for e in exemples:
        if id(e) in ids_test:
            continue
        if e.synthetique and (e.source in fichiers_test or e.source_signeur in signeurs_test):
            fuites += 1
            continue
        train.append(e)
    if fuites:
        log.info("%d clips synthétiques écartés de l'entraînement (issus de clips de test).", fuites)
    return train, test
