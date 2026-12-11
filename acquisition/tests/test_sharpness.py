"""ACQ-02 : mesure de netteté et détection des images floues."""

import cv2
import numpy as np

from acquisition.sharpness import is_blurry, laplacian_variance


def _damier() -> np.ndarray:
    ligne = np.tile(np.array([0, 255], dtype=np.uint8), 32)
    return np.vstack([ligne if i % 2 == 0 else 255 - ligne for i in range(64)])


def test_image_nette_a_une_variance_elevee():
    assert laplacian_variance(_damier()) > 1000


def test_image_floutee_a_une_variance_plus_faible():
    nette = _damier()
    floue = cv2.GaussianBlur(nette, (15, 15), 5)
    assert laplacian_variance(floue) < laplacian_variance(nette) / 10


def test_image_uniforme_a_une_variance_nulle():
    assert laplacian_variance(np.full((48, 48), 128, np.uint8)) == 0.0


def test_accepte_une_image_couleur():
    couleur = cv2.cvtColor(_damier(), cv2.COLOR_GRAY2BGR)
    assert laplacian_variance(couleur) > 1000


def test_signale_une_image_floue():
    assert is_blurry(np.full((48, 48), 128, np.uint8), threshold=100.0)
    assert not is_blurry(_damier(), threshold=100.0)


def test_image_vide_est_refusee():
    import pytest

    from acquisition.errors import FrameError

    with pytest.raises(FrameError):
        laplacian_variance(np.empty((0, 0), np.uint8))
