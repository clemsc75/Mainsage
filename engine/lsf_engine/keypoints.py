"""MOT-01 : points clés du corps, des deux mains et du visage (MediaPipe Holistic).

Vecteur par image (1662 valeurs) : pose 33 x (x, y, z, visibilité), main gauche 21 x 3,
main droite 21 x 3, visage 468 x 3. Une partie non détectée vaut zéro.
MediaPipe est derrière l'interface `Extracteur` pour tester sans le modèle.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Protocol

import numpy as np

from .errors import EnregistrementError

log = logging.getLogger(__name__)

N_POSE, N_MAIN, N_VISAGE = 33, 21, 468
DIM_POSE = N_POSE * 4
DIM_MAIN = N_MAIN * 3
DIM_VISAGE = N_VISAGE * 3
DIM_IMAGE = DIM_POSE + 2 * DIM_MAIN + DIM_VISAGE  # 1662


class Extracteur(Protocol):
    """Interface d'un extracteur de points clés."""
    def traiter(self, image_rgb: np.ndarray): ...

    def fermer(self) -> None: ...


def _points(liste, n: int, avec_visibilite: bool) -> np.ndarray:
    if liste is None:
        return np.zeros(n * (4 if avec_visibilite else 3), np.float32)
    if avec_visibilite:
        return np.array([[p.x, p.y, p.z, p.visibility] for p in liste.landmark], np.float32).ravel()
    return np.array([[p.x, p.y, p.z] for p in liste.landmark], np.float32).ravel()


def aplatir(resultat) -> np.ndarray:
    """Résultat MediaPipe Holistic -> vecteur de DIM_IMAGE valeurs."""
    return np.concatenate(
        [
            _points(resultat.pose_landmarks, N_POSE, True),
            _points(resultat.left_hand_landmarks, N_MAIN, False),
            _points(resultat.right_hand_landmarks, N_MAIN, False),
            _points(resultat.face_landmarks, N_VISAGE, False),
        ]
    )


class ExtracteurMediaPipe:
    """Holistic en mode vidéo ; `complexite` 0 = « lite » (CPU du portable)."""

    def __init__(self, complexite: int = 1) -> None:
        import mediapipe as mp

        self._h = mp.solutions.holistic.Holistic(
            static_image_mode=False,
            model_complexity=complexite,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5,
        )

    def traiter(self, image_rgb: np.ndarray):
        """Analyse une image RGB avec MediaPipe Holistic."""
        return self._h.process(image_rgb)

    def fermer(self) -> None:
        """Libère le modèle MediaPipe."""
        self._h.close()


def extraire_video(chemin: Path | str, extracteur: Extracteur) -> np.ndarray:
    """Vidéo -> tableau (images, DIM_IMAGE) de float32."""
    import cv2

    cap = cv2.VideoCapture(str(chemin))
    if not cap.isOpened():
        raise EnregistrementError(f"Vidéo illisible : {chemin}")
    lignes = []
    try:
        while True:
            ok, bgr = cap.read()
            if not ok:
                break
            lignes.append(aplatir(extracteur.traiter(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))))
    finally:
        cap.release()
    if not lignes:
        raise EnregistrementError(f"Aucune image dans la vidéo : {chemin}")
    return np.stack(lignes)
