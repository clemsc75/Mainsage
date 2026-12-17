"""Segments du squelette (bras, buste, tête, mains) à tracer par-dessus l'image de débogage."""
from __future__ import annotations

import numpy as np

from ..keypoints import DIM_MAIN, DIM_POSE

# Indices de la pose MediaPipe : tête, buste, bras.
LIAISONS_POSE = [(0, 11), (0, 12), (11, 12), (11, 13), (13, 15), (12, 14), (14, 16), (11, 23), (12, 24), (23, 24)]
# Main MediaPipe (21 points) : pouce et quatre doigts, paume.
LIAISONS_MAIN = [
    (0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8), (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16), (13, 17), (17, 18), (18, 19), (19, 20), (0, 17),
]
VISIBILITE_MIN = 0.5


def _px(x: float, y: float, largeur: int, hauteur: int) -> tuple[int, int]:
    return round(x * largeur), round(y * hauteur)


def segments_squelette(vecteur: np.ndarray, largeur: int, hauteur: int) -> list[tuple[tuple[int, int], tuple[int, int]]]:
    """Liste de segments ((x1, y1), (x2, y2)) en pixels ; les points absents sont ignorés."""
    segments = []
    pose = vecteur[:DIM_POSE].reshape(-1, 4)
    for a, b in LIAISONS_POSE:
        if pose[a, 3] >= VISIBILITE_MIN and pose[b, 3] >= VISIBILITE_MIN:
            segments.append((_px(pose[a, 0], pose[a, 1], largeur, hauteur), _px(pose[b, 0], pose[b, 1], largeur, hauteur)))
    for debut in (DIM_POSE, DIM_POSE + DIM_MAIN):
        main = vecteur[debut : debut + DIM_MAIN].reshape(-1, 3)
        if not main.any():
            continue
        for a, b in LIAISONS_MAIN:
            segments.append((_px(main[a, 0], main[a, 1], largeur, hauteur), _px(main[b, 0], main[b, 1], largeur, hauteur)))
    return segments
