"""ACQ-03 : détection du signeur par la posture (MediaPipe Pose), avec un faux moteur de posture."""

from types import SimpleNamespace as NS

import numpy as np
import pytest

from acquisition.detector import PersonDetector, PoseDetector
from acquisition.framing import Box

IMAGE = np.zeros((100, 200, 3), np.uint8)  # hauteur 100, largeur 200


def _points(**visibles: tuple[float, float]) -> list:
    """33 points de posture, tous invisibles sauf ceux donnés par indice (p0=nez, p11=épaule gauche…)."""
    pts = [NS(x=0.0, y=0.0, visibility=0.0) for _ in range(33)]
    for nom, (x, y) in visibles.items():
        pts[int(nom[1:])] = NS(x=x, y=y, visibility=0.9)
    return pts


class FauxMoteur:
    def __init__(self, points):
        self._points = points

    def close(self):
        pass

    def process(self, rgb):
        if self._points is None:
            return NS(pose_landmarks=None)
        return NS(pose_landmarks=NS(landmark=self._points))


def test_est_un_detecteur():
    assert isinstance(PoseDetector(pose=FauxMoteur(None)), PersonDetector)


def test_boite_englobant_la_tete_les_epaules_et_les_mains_visibles():
    pts = _points(p0=(0.5, 0.2), p11=(0.4, 0.5), p12=(0.6, 0.5), p15=(0.3, 0.8))
    box = PoseDetector(pose=FauxMoteur(pts)).detect(IMAGE)
    # x de 0,3 à 0,6 (60 à 120 px) ; y de 0,2 (20 px) remonté de 0,6 x (50 - 20) = 18 px pour la tête, jusqu'à 0,8 (80 px)
    assert box == Box(60, 2, 60, 78)


def test_les_points_invisibles_sont_ignores():
    pts = _points(p0=(0.5, 0.2), p11=(0.4, 0.5), p12=(0.6, 0.5))
    pts[16] = NS(x=0.99, y=0.99, visibility=0.1)  # poignet douteux
    box = PoseDetector(pose=FauxMoteur(pts)).detect(IMAGE)
    assert box.x + box.w <= 120 and box.y + box.h <= 50


def test_pas_assez_de_points_visibles_donne_none():
    pts = _points(p0=(0.5, 0.2), p11=(0.4, 0.5))
    assert PoseDetector(pose=FauxMoteur(pts)).detect(IMAGE) is None


def test_sans_tete_visible_ce_n_est_pas_un_signeur():
    pts = _points(p11=(0.4, 0.5), p12=(0.6, 0.5), p13=(0.3, 0.7), p14=(0.7, 0.7))  # un tee-shirt sur un cintre
    assert PoseDetector(pose=FauxMoteur(pts)).detect(IMAGE) is None


def test_sans_une_epaule_visible_ce_n_est_pas_un_signeur():
    pts = _points(p0=(0.5, 0.2), p11=(0.4, 0.5), p15=(0.3, 0.8), p16=(0.7, 0.8))
    assert PoseDetector(pose=FauxMoteur(pts)).detect(IMAGE) is None


def test_ancres_peu_visibles_refusees():
    pts = _points(p0=(0.5, 0.2), p11=(0.4, 0.5), p12=(0.6, 0.5))
    pts[0] = NS(x=0.5, y=0.2, visibility=0.55)  # entre 0,5 et 0,6 : trop incertain pour piloter la caméra
    assert PoseDetector(pose=FauxMoteur(pts)).detect(IMAGE) is None


def test_aucune_posture_donne_none():
    assert PoseDetector(pose=FauxMoteur(None)).detect(IMAGE) is None


def test_la_boite_reste_dans_l_image():
    pts = _points(p0=(-0.2, -0.1), p11=(0.5, 0.5), p12=(1.3, 1.4))
    box = PoseDetector(pose=FauxMoteur(pts)).detect(IMAGE)
    assert box.x >= 0 and box.y >= 0 and box.x + box.w <= 200 and box.y + box.h <= 100


def test_le_vrai_moteur_ne_trouve_personne_dans_une_image_vide():
    detecteur = PoseDetector()
    try:
        assert detecteur.detect(np.zeros((360, 640, 3), np.uint8)) is None
    finally:
        detecteur.close()


def test_tete_hors_champ_quand_seuls_le_bassin_et_les_jambes_sont_visibles():
    """Le signeur se lève vite : sa tête sort par le haut, on doit monter la caméra."""
    pts = _points(p23=(0.45, 0.6), p24=(0.55, 0.6), p25=(0.45, 0.85), p26=(0.55, 0.85))
    box = PoseDetector(pose=FauxMoteur(pts)).detect(IMAGE)
    assert box is not None and box.tete_hors_champ


def test_tete_visible_par_defaut():
    pts = _points(p0=(0.5, 0.2), p11=(0.4, 0.5), p12=(0.6, 0.5), p15=(0.3, 0.8))
    assert not PoseDetector(pose=FauxMoteur(pts)).detect(IMAGE).tete_hors_champ


def test_un_bassin_seul_ne_suffit_pas():
    pts = _points(p23=(0.45, 0.6), p24=(0.55, 0.6))
    assert PoseDetector(pose=FauxMoteur(pts)).detect(IMAGE) is None
