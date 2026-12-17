"""ACQ-02 : netteté d'une image par la variance du laplacien."""

import cv2
import numpy as np

from .errors import FrameError

SEUIL_FLOU_DEFAUT = 100.0


def laplacian_variance(image: np.ndarray) -> float:
    """Plus la valeur est basse, plus l'image est floue."""
    if image is None or image.size == 0:
        raise FrameError("image vide")
    gris = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
    return float(cv2.Laplacian(gris, cv2.CV_64F).var())


def is_blurry(image: np.ndarray, threshold: float = SEUIL_FLOU_DEFAUT) -> bool:
    """Vrai si la variance du laplacien de l'image est sous le seuil (image floue)."""
    return laplacian_variance(image) < threshold
