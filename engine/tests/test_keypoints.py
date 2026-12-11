"""MOT-01 : extraction des points clés (corps, deux mains, visage) image par image."""
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from lsf_engine.errors import EnregistrementError
from lsf_engine.keypoints import (
    DIM_IMAGE,
    aplatir,
    extraire_video,
)


def pts(n, valeur, avec_visibilite=False):
    def p(i):
        d = dict(x=valeur + i, y=valeur, z=0.0)
        if avec_visibilite:
            d["visibility"] = 0.9
        return SimpleNamespace(**d)

    return SimpleNamespace(landmark=[p(i) for i in range(n)])


def resultat(pose=True, gauche=True, droite=True, visage=True):
    return SimpleNamespace(
        pose_landmarks=pts(33, 0.1, True) if pose else None,
        left_hand_landmarks=pts(21, 0.2) if gauche else None,
        right_hand_landmarks=pts(21, 0.3) if droite else None,
        face_landmarks=pts(468, 0.4) if visage else None,
    )


def test_dimension_d_une_image():
    assert DIM_IMAGE == 33 * 4 + 21 * 3 * 2 + 468 * 3 == 1662
    assert aplatir(resultat()).shape == (DIM_IMAGE,)


def test_main_absente_donne_des_zeros_a_sa_place():
    v = aplatir(resultat(gauche=False))
    debut = 33 * 4
    assert np.all(v[debut : debut + 63] == 0)
    assert np.any(v[debut + 63 : debut + 126] != 0)


def test_rien_detecte_donne_un_vecteur_nul():
    v = aplatir(resultat(False, False, False, False))
    assert v.shape == (DIM_IMAGE,) and not v.any()


class ExtracteurFaux:
    def __init__(self):
        self.appels = 0

    def traiter(self, image_rgb):
        self.appels += 1
        return resultat()

    def fermer(self):
        pass


def ecrire_video(chemin, n=6):
    w = cv2.VideoWriter(str(chemin), cv2.VideoWriter_fourcc(*"mp4v"), 10, (64, 48))
    for _ in range(n):
        w.write(np.zeros((48, 64, 3), np.uint8))
    w.release()


def test_extraire_video_une_ligne_par_image(tmp_path):
    v = tmp_path / "a.mp4"
    ecrire_video(v, 6)
    ext = ExtracteurFaux()
    seq = extraire_video(v, ext)
    assert seq.shape == (6, DIM_IMAGE)
    assert ext.appels == 6
    assert seq.dtype == np.float32


def test_extraire_video_illisible(tmp_path):
    with pytest.raises(EnregistrementError):
        extraire_video(tmp_path / "absent.mp4", ExtracteurFaux())
