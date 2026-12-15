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


def test_capture_tolere_les_trous_de_la_source():
    from lsf_engine.errors import AucuneImageError

    class Trouee:
        def __init__(self):
            self.n = 0

        def lire(self):
            self.n += 1
            if self.n % 2:
                raise AucuneImageError("rien")
            return np.zeros((4, 4, 3), np.uint8)

    images, duree = capturer_duree(Trouee(), 1.0, horloge=Horloge(0.1))
    assert 3 <= len(images) <= 6


def test_capture_sans_aucune_image_reste_une_erreur():
    from lsf_engine.errors import AucuneImageError

    class Muette:
        def lire(self):
            raise AucuneImageError("rien")

    with pytest.raises(EnregistrementError):
        capturer_duree(Muette(), 1.0, horloge=Horloge(0.1))


def test_avant_image_recoit_le_temps_ecoule_depuis_le_debut():
    vus = []
    capturer_duree(SourceInfinie(), 1.0, horloge=Horloge(0.25), avant_image=lambda im, ecoule: vus.append(ecoule))
    assert vus == sorted(vus) and vus[0] < 0.5 and vus[-1] > 0.5
