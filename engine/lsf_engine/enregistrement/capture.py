"""Capture d'un exemple : la source vidéo et l'écrivain sont derrière des interfaces testables."""
from __future__ import annotations

from pathlib import Path
from typing import Protocol

import numpy as np

from ..errors import EnregistrementError


class SourceVideo(Protocol):
    """Interface d'une source d'images pour l'enregistreur."""
    def lire(self) -> np.ndarray | None:
        """Image BGR suivante, ou None en fin de flux."""

    def fermer(self) -> None: ...


class EcrivainVideo(Protocol):
    """Interface d'un écrivain de fichier vidéo."""
    def ecrire(self, image: np.ndarray) -> None: ...

    def fermer(self) -> None: ...


def enregistrer_exemple(source: SourceVideo, ecrivain: EcrivainVideo, nb_images_max: int) -> int:
    """Copie jusqu'à `nb_images_max` images de la source vers l'écrivain ; renvoie le nombre copié."""
    n = 0
    try:
        while n < nb_images_max:
            image = source.lire()
            if image is None:
                break
            ecrivain.ecrire(image)
            n += 1
    finally:
        ecrivain.fermer()
    if n == 0:
        raise EnregistrementError("Aucune image reçue de la source vidéo.")
    return n


class SourceOpenCV:
    """Webcam (indice) ou fichier vidéo lus par OpenCV."""

    def __init__(self, origine: int | str) -> None:
        import cv2

        self._cap = cv2.VideoCapture(origine)
        if not self._cap.isOpened():
            raise EnregistrementError(f"Impossible d'ouvrir la source vidéo {origine!r}.")

    @property
    def fps(self) -> float:
        """Cadence de la source (30 par défaut si inconnue)."""
        return float(self._cap.get(5) or 30.0)  # CAP_PROP_FPS

    @property
    def taille(self) -> tuple[int, int]:
        """Taille des images (largeur, hauteur)."""
        return int(self._cap.get(3)), int(self._cap.get(4))  # largeur, hauteur

    def lire(self) -> np.ndarray | None:
        """Image suivante, ou None en fin de flux."""
        ok, image = self._cap.read()
        return image if ok else None

    def fermer(self) -> None:
        """Libère la webcam ou le fichier."""
        self._cap.release()


class EcrivainOpenCV:
    """Écrit une vidéo MP4 avec OpenCV."""
    def __init__(self, chemin: Path, fps: float, taille: tuple[int, int]) -> None:
        import cv2

        chemin.parent.mkdir(parents=True, exist_ok=True)
        self._w = cv2.VideoWriter(str(chemin), cv2.VideoWriter_fourcc(*"mp4v"), fps, taille)
        if not self._w.isOpened():
            raise EnregistrementError(f"Impossible d'écrire {chemin}.")

    def ecrire(self, image: np.ndarray) -> None:
        """Écrit une image."""
        self._w.write(image)

    def fermer(self) -> None:
        """Ferme le fichier vidéo."""
        self._w.release()
