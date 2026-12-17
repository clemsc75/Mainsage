"""ACQ-05 : présélection par seuil de différence avec la dernière image transmise."""

import math

import cv2
import numpy as np

from .errors import ConfigError

TAILLE_COMPARAISON = (64, 64)


def _reduite(image: np.ndarray) -> np.ndarray:
    gris = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
    return cv2.resize(gris, TAILLE_COMPARAISON, interpolation=cv2.INTER_AREA).astype(np.float32)


def difference_percent(a: np.ndarray, b: np.ndarray) -> float:
    """Différence moyenne absolue entre deux images, de 0 à 100 %, indépendante de la résolution."""
    return float(np.abs(_reduite(a) - _reduite(b)).mean() / 255.0 * 100.0)


class FrameSelector:
    """Ne retient une image que si elle diffère assez de la dernière image retenue."""

    def __init__(self, threshold_percent: float):
        self.threshold_percent = threshold_percent
        self._derniere: np.ndarray | None = None

    @property
    def threshold_percent(self) -> float:
        """Seuil de différence (en %) en dessous duquel une image est jugée identique à la précédente."""
        return self._seuil

    @threshold_percent.setter
    def threshold_percent(self, valeur: float) -> None:
        if not (0.0 <= valeur <= 100.0) or math.isnan(valeur):
            raise ConfigError(f"seuil de différence hors de 0 à 100 % : {valeur}")
        self._seuil = float(valeur)

    def offer(self, image: np.ndarray) -> bool:
        """Vrai si l'image diffère assez de la dernière retenue ; elle devient alors la nouvelle référence."""
        if self._derniere is not None and difference_percent(image, self._derniere) <= self._seuil:
            return False
        self._derniere = image
        return True
