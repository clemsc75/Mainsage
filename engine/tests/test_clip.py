"""Capture d'un clip à durée fixe, horloge injectée."""
import numpy as np
import pytest

from lsf_engine.enregistrement.clip import capturer_duree, ecrire_clip
from lsf_engine.errors import EnregistrementError


class Horloge:
    def __init__(self, pas):
        self.t, self.pas = 0.0, pas

    def __call__(self):
        self.t += self.pas
        return self.t


class SourceInfinie:
    def lire(self):
        return np.zeros((10, 6, 3), np.uint8)

    def fermer(self):
        pass


def test_capture_exactement_la_duree_demandee():
    images, duree = capturer_duree(SourceInfinie(), 3.0, horloge=Horloge(0.1))
    assert duree == pytest.approx(3.0, abs=0.15)
    assert 28 <= len(images) <= 31


def test_aucune_image_est_une_erreur():
    class Vide(SourceInfinie):
        def lire(self):
            return None

    with pytest.raises(EnregistrementError):
        capturer_duree(Vide(), 1.0, horloge=Horloge(0.1))


def test_ecrire_clip_redimensionne_a_la_taille_de_la_premiere_image(tmp_path):
    import cv2

    images = [np.zeros((20, 12, 3), np.uint8), np.zeros((24, 14, 3), np.uint8)]
    chemin = tmp_path / "a" / "x.mp4"
    ecrire_clip(chemin, images, fps=10.0)
    cap = cv2.VideoCapture(str(chemin))
    ok, im = cap.read()
    assert ok and im.shape[:2] == (20, 12)
