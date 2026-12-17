"""MOT-02 : découpe le flux de points clés en segments, un par geste (mains levées).

Geste = au moins une main levée (poignet au-dessus du bas du buste). Début après
`images_debut` images actives consécutives, fin après `images_fin` images au repos.
Les segments plus courts que `longueur_min` sont ignorés.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

EPAULE_G, EPAULE_D, POIGNET_G, POIGNET_D = 11, 12, 15, 16
VISIBILITE_MIN = 0.5


@dataclass(frozen=True)
class Segment:
    """Séquence de points clés correspondant à un geste."""
    premiere_image: int
    derniere_image: int
    points: np.ndarray  # (images, DIM_IMAGE)


def mains_actives(image: np.ndarray, marge: float = 1.2, ratio: float = 1.0) -> bool:
    """Vrai si un poignet est levé : y (vers le bas) < y des épaules + marge x largeur d'épaules.

    Les points MediaPipe sont des fractions de la largeur (x) et de la hauteur (y) de l'image : la largeur des
    épaules est donc ramenée en fraction de la hauteur en la multipliant par `ratio` = largeur / hauteur de
    l'image. Sans cela, dans un cadre portrait 9:16 (ratio 0,56) la limite tombait 1,8 fois trop bas, sous
    l'image, et des poignets baissés restaient « levés ». `ratio` = 1 garde la règle d'origine.
    """

    def pose(i):
        return image[i * 4 : i * 4 + 4]

    g, d = pose(EPAULE_G), pose(EPAULE_D)
    if g[3] < VISIBILITE_MIN or d[3] < VISIBILITE_MIN:
        return False
    largeur = abs(g[0] - d[0]) * ratio
    if largeur < 1e-6:
        return False
    limite = (g[1] + d[1]) / 2 + marge * largeur
    return any(p[3] >= VISIBILITE_MIN and p[1] < limite for p in (pose(POIGNET_G), pose(POIGNET_D)))


class Segmenteur:
    """Découpe le flux de points clés en segments, un par geste (mains levées)."""
    def __init__(self, images_debut: int = 3, images_fin: int = 5, longueur_min: int = 8) -> None:
        self.images_debut, self.images_fin, self.longueur_min = images_debut, images_fin, longueur_min
        self._actives = 0
        self._repos = 0
        self._tampon: list[tuple[int, np.ndarray]] = []
        self._geste = False

    @property
    def en_geste(self) -> bool:
        """Vrai si un geste est en cours."""
        return self._geste

    def pousser(self, numero: int, image: np.ndarray, ratio: float = 1.0) -> Segment | None:
        """Ajoute une image ; renvoie un Segment quand un geste vient de se terminer.

        `ratio` : largeur / hauteur de l'image d'où viennent les points (voir `mains_actives`)."""
        if mains_actives(image, ratio=ratio):
            self._actives += 1
            self._repos = 0
        else:
            self._repos += 1
            self._actives = 0

        if not self._geste:
            self._tampon.append((numero, image))
            self._tampon = self._tampon[-self.images_debut :]
            if self._actives >= self.images_debut:
                self._geste = True
            return None

        self._tampon.append((numero, image))
        if self._repos >= self.images_fin:
            return self._clore(retirer=self.images_fin)
        return None

    def vider(self) -> Segment | None:
        """Termine un geste encore en cours à la fin du flux."""
        if not self._geste:
            return None
        return self._clore(retirer=self._repos)

    def _clore(self, retirer: int) -> Segment | None:
        utiles = self._tampon[: len(self._tampon) - retirer] if retirer else self._tampon
        self._tampon, self._geste, self._actives, self._repos = [], False, 0, 0
        if len(utiles) < self.longueur_min:
            return None
        return Segment(utiles[0][0], utiles[-1][0], np.stack([im for _, im in utiles]))
