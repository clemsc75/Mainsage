"""Séance guidée d'un mot : enchaîne consignes, captures de durée fixe et enregistrement des métadonnées."""
from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Callable

import numpy as np

from .capture import SourceVideo
from .clip import capturer_duree, ecrire_clip
from .guide import Etat, Guide, Phase
from .session import SessionEnregistrement

log = logging.getLogger("lsf_engine.enregistrement")

# `afficher` reçoit l'état et l'image courante ; il renvoie "q" pour interrompre (jamais pendant une capture).
Afficheur = Callable[[Etat, np.ndarray | None], str | None]


def jouer_mot(
    session: SessionEnregistrement,
    guide: Guide,
    source: SourceVideo,
    horloge: Callable[[], float] = time.monotonic,
    afficher: Afficheur = lambda etat, image: None,
    ecrire: Callable[[Path, list[np.ndarray], float], None] = ecrire_clip,
    apres_clip: Callable[[Path], None] | None = None,
) -> int:
    """Déroule le guide jusqu'au bout ; renvoie le nombre de clips enregistrés."""
    enregistres = 0
    while True:
        etat = guide.avancer(horloge())
        if etat.phase is Phase.TERMINE:
            return enregistres
        if etat.debut_capture:
            consigne = etat.consigne or guide.consignes[etat.index]
            images, duree = capturer_duree(
                source, guide.duree, horloge, avant_image=lambda im: afficher(etat, im)
            )
            fps = len(images) / duree
            chemin = session.prochain_chemin(guide.signe)
            ecrire(chemin, images, fps)
            session.enregistrer_meta(guide.signe, chemin, nb_images=len(images), fps=fps,
                                     consigne=consigne.code)
            enregistres += 1
            log.info("Enregistré %s (%d images, %.1f i/s, %s)", chemin, len(images), fps, consigne.code)
            if apres_clip:
                apres_clip(chemin)
            continue
        image = source.lire()
        if afficher(etat, image) == "q":
            return enregistres
