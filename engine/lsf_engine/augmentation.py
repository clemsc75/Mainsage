"""Augmentation de données sur les points clés normalisés (tableau (T, 342) de x, y, z).

Essentielle ici : le jeu public n'offre qu'une vidéo par signe. Les points absents
(mains non détectées, valeurs à zéro) restent à zéro après transformation.
"""
from __future__ import annotations

import numpy as np


def augmenter(
    x: np.ndarray,
    rng: np.random.Generator,
    rotation_max: float = 0.15,
    echelle: float = 0.1,
    decalage: float = 0.1,
    bruit: float = 0.01,
    etirement_max: float = 0.25,
    p_perte_main: float = 0.05,
) -> np.ndarray:
    """Applique une augmentation aléatoire (rotation, échelle, décalage, bruit, étirement, perte d'une main) à une séquence de points clés."""
    t = x.shape[0]
    pts = x.reshape(t, -1, 3).copy()
    absents = ~pts.any(axis=2)

    # Rotation du plan image (radians), échelle et décalage globaux.
    a = rng.uniform(-rotation_max, rotation_max)
    c, s = np.cos(a), np.sin(a)
    xy = pts[:, :, :2] @ np.array([[c, s], [-s, c]], np.float32)
    pts[:, :, :2] = xy * rng.uniform(1 - echelle, 1 + echelle) + rng.uniform(-decalage, decalage, 2)

    # Étirement temporel : lecture à une vitesse aléatoire, puis retour à T pas.
    vitesse = rng.uniform(1 - etirement_max, 1 + etirement_max)
    src = np.clip(np.linspace(0, (t - 1) * vitesse, t), 0, t - 1)
    bas = np.floor(src).astype(int)
    haut = np.minimum(bas + 1, t - 1)
    w = (src - bas)[:, None, None].astype(np.float32)
    pts = pts[bas] * (1 - w) + pts[haut] * w
    absents = absents[bas] | absents[haut]

    pts += rng.normal(scale=bruit, size=pts.shape).astype(np.float32)

    # Perte aléatoire d'images pour les mains (détection manquée).
    perdues = rng.random(t) < p_perte_main
    absents[perdues, 33 : 33 + 42] = True

    pts[absents] = 0.0
    return pts.reshape(t, -1).astype(np.float32)
