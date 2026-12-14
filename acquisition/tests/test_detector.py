"""ACQ-03 : détection de personne derrière l'interface PersonDetector."""

import numpy as np

from acquisition.detector import FakePersonDetector, HogPersonDetector, PersonDetector
from acquisition.framing import Box


def test_le_faux_detecteur_rejoue_ses_boites():
    detecteur = FakePersonDetector([Box(1, 2, 3, 4), None])
    image = np.zeros((10, 10, 3), np.uint8)
    assert detecteur.detect(image) == Box(1, 2, 3, 4)
    assert detecteur.detect(image) is None
    assert detecteur.detect(image) is None  # liste épuisée : personne


def test_hog_ne_trouve_personne_dans_une_image_vide():
    detecteur = HogPersonDetector()
    assert isinstance(detecteur, PersonDetector)
    assert detecteur.detect(np.zeros((240, 320, 3), np.uint8)) is None


def test_hog_ignore_une_image_plus_petite_que_sa_fenetre():
    assert HogPersonDetector().detect(np.zeros((48, 64, 3), np.uint8)) is None
