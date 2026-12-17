"""Prétraitement des séquences : réduction, normalisation (épaules), ré-échantillonnage."""
from __future__ import annotations

import numpy as np

from .keypoints import DIM_MAIN, DIM_POSE, N_POSE

# Points du visage utiles aux signes : lèvres, yeux, sourcils, nez (indices MediaPipe).
VISAGE_UTILE = (
    61, 185, 40, 39, 37, 0, 267, 269, 270, 409, 291, 375, 321, 405, 314, 17, 84, 181, 91, 146,
    33, 133, 159, 145, 362, 263, 386, 374,
    70, 63, 105, 66, 107, 336, 296, 334, 293, 300,
    1,
)
EPAULE_G, EPAULE_D = 11, 12

DIM_REDUITE = (N_POSE + 2 * 21 + len(VISAGE_UTILE)) * 3  # 342


def reduire(seq: np.ndarray) -> np.ndarray:
    """(T, 1662) -> (T, 342) : pose (x, y, z), deux mains, visage utile."""
    t = seq.shape[0]
    pose = seq[:, :DIM_POSE].reshape(t, N_POSE, 4)[:, :, :3].reshape(t, -1)
    mains = seq[:, DIM_POSE : DIM_POSE + 2 * DIM_MAIN]
    visage = seq[:, DIM_POSE + 2 * DIM_MAIN :].reshape(t, -1, 3)[:, VISAGE_UTILE, :].reshape(t, -1)
    return np.concatenate([pose, mains, visage], axis=1).astype(np.float32)


def normaliser(seq: np.ndarray) -> np.ndarray:
    """Centre sur le milieu des épaules, échelle = largeur des épaules (par image).

    Les points absents (tous à zéro) restent à zéro.
    """
    t = seq.shape[0]
    pts = seq.reshape(t, -1, 3).astype(np.float32)
    absents = ~pts.any(axis=2, keepdims=True)
    g, d = pts[:, EPAULE_G, :], pts[:, EPAULE_D, :]
    centre = ((g + d) / 2)[:, None, :]
    largeur = np.linalg.norm((g - d)[:, :2], axis=1)
    echelle = np.where(largeur > 1e-6, largeur, 1.0)[:, None, None]
    sortie = (pts - centre) / echelle
    sortie[np.broadcast_to(absents, sortie.shape)] = 0.0
    return sortie.reshape(t, -1)


def reechantillonner(seq: np.ndarray, longueur: int) -> np.ndarray:
    """Interpolation linéaire sur `longueur` pas de temps (extrémités conservées)."""
    t = seq.shape[0]
    if t == 1:
        return np.repeat(seq, longueur, axis=0)
    src = np.linspace(0, t - 1, longueur)
    bas = np.floor(src).astype(int)
    haut = np.minimum(bas + 1, t - 1)
    w = (src - bas)[:, None]
    return (seq[bas] * (1 - w) + seq[haut] * w).astype(seq.dtype)
