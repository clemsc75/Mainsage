"""Séance guidée d'un mot : enchaîne consignes, captures de durée fixe et enregistrement des métadonnées."""
from __future__ import annotations

import logging
import time
from dataclasses import replace
from pathlib import Path
from typing import Callable

import numpy as np

from ..errors import AucuneImageError
from .capture import SourceVideo
from .clip import capturer_duree, ecrire_clip
from .guide import Etat, Guide, Phase
from .session import SessionEnregistrement

log = logging.getLogger("lsf_engine.enregistrement")

# `afficher` reçoit l'état et l'image courante ; il renvoie "q" pour interrompre (jamais pendant une capture).
# En mode manuel il renvoie aussi " " (lancer / garder) et "x" (supprimer le clip qu'on vient de filmer).
Afficheur = Callable[[Etat, np.ndarray | None], str | None]


def jouer_mot(
    session: SessionEnregistrement,
    guide: Guide,
    source: SourceVideo,
    horloge: Callable[[], float] = time.monotonic,
    afficher: Afficheur = lambda etat, image: None,
    ecrire: Callable[[Path, list[np.ndarray], float], None] = ecrire_clip,
    apres_clip: Callable[[Path], None] | None = None,
    apres_suppression: Callable[[Path], None] | None = None,
) -> int:
    """Déroule le guide jusqu'au bout ; renvoie le nombre de clips enregistrés."""
    enregistres = 0
    dernier: tuple[Path, list[np.ndarray], float] | None = None  # chemin, images, cadence du clip à relire
    debut_relecture: float | None = None
    derniere: np.ndarray | None = None
    while True:
        etat = guide.avancer(horloge())
        if etat.phase is Phase.TERMINE:
            return enregistres
        if etat.debut_capture:
            consigne = etat.consigne or guide.consignes[etat.index]
            images, duree = capturer_duree(
                source, guide.duree, horloge, avant_image=lambda im, ecoule: afficher(replace(etat, restant=max(guide.duree - ecoule, 0.0)), im)
            )
            fps = len(images) / duree
            chemin = session.prochain_chemin(guide.signe)
            ecrire(chemin, images, fps)
            session.enregistrer_meta(guide.signe, chemin, nb_images=len(images), fps=fps,
                                     consigne=consigne.code)
            enregistres += 1
            dernier, debut_relecture = (chemin, images, fps), None
            log.info("Enregistré %s (%d images, %.1f i/s, %s)", chemin, len(images), fps, consigne.code)
            if apres_clip:
                apres_clip(chemin)
            continue
        try:
            image = source.lire()
            derniere = image if image is not None else derniere
        except AucuneImageError:
            image = derniere  # flux interrompu : on garde la dernière image et la fenêtre reste réactive
        if etat.phase is Phase.RELECTURE and dernier:
            _, clip, cadence = dernier
            maintenant = horloge()
            debut_relecture = maintenant if debut_relecture is None else debut_relecture
            image = clip[int((maintenant - debut_relecture) * cadence) % len(clip)]
        touche = afficher(etat, image)
        if touche == "q":
            return enregistres
        if etat.phase is Phase.ATTENTE and touche == " ":
            guide.lancer(horloge())
        elif etat.phase is Phase.RELECTURE and dernier and touche == " ":
            guide.garder()
        elif etat.phase is Phase.RELECTURE and dernier and touche == "x":
            session.supprimer(dernier[0])
            enregistres -= 1
            if apres_suppression:
                apres_suppression(dernier[0])
            guide.refaire()
