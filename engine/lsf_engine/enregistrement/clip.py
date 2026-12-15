"""Capture d'un clip de durée fixe (l'arrêt vient de l'horloge, pas du clavier) et écriture en mp4."""
from __future__ import annotations

import time
from pathlib import Path
from typing import Callable

import numpy as np

from ..errors import AucuneImageError, EnregistrementError
from .capture import SourceVideo


def capturer_duree(source: SourceVideo, duree_s: float, horloge: Callable[[], float] = time.monotonic,
                   avant_image: Callable[[np.ndarray, float], None] | None = None) -> tuple[list[np.ndarray], float]:
    """Lit la source pendant `duree_s` ; renvoie (images, durée réelle) pour en déduire la cadence.

    `avant_image(image, ecoule)` est appelé pour chaque image avec les secondes écoulées depuis le début.
    """
    debut = horloge()
    images: list[np.ndarray] = []
    while (maintenant := horloge()) - debut < duree_s:
        try:
            image = source.lire()
        except AucuneImageError:
            continue  # trou dans le flux : le temps continue de s'écouler, le clip aura moins d'images
        if image is None:
            break
        images.append(image)
        if avant_image:
            avant_image(image, maintenant - debut)
    if not images:
        raise EnregistrementError("Aucune image reçue pendant la capture.")
    return images, max(horloge() - debut, 1e-6)


def ecrire_clip(chemin: Path, images: list[np.ndarray], fps: float) -> None:
    """Écrit les images ; celles de taille différente (recadrage mobile) sont ramenées à la première."""
    import cv2

    h, w = images[0].shape[:2]
    chemin.parent.mkdir(parents=True, exist_ok=True)
    ecrivain = cv2.VideoWriter(str(chemin), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    if not ecrivain.isOpened():
        raise EnregistrementError(f"Impossible d'écrire {chemin}.")
    try:
        for image in images:
            ecrivain.write(image if image.shape[:2] == (h, w) else cv2.resize(image, (w, h)))
    finally:
        ecrivain.release()
