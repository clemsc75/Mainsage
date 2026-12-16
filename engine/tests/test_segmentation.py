"""MOT-02 : découpage du flux de points clés en séquences correspondant à un signe."""
import numpy as np

from lsf_engine.keypoints import DIM_IMAGE
from lsf_engine.segmentation import Segmenteur, mains_actives


def image(y_poignets: float | None, y_epaules=0.3, largeur=0.2) -> np.ndarray:
    """Vecteur brut avec épaules en y=0.3 et poignets à y_poignets (None = absents)."""
    v = np.zeros(DIM_IMAGE, np.float32)
    for i, x in ((11, 0.6), (12, 0.4)):
        v[i * 4 : i * 4 + 4] = (x, y_epaules, 0.0, 1.0)
    if y_poignets is not None:
        for i in (15, 16):
            v[i * 4 : i * 4 + 4] = (0.5, y_poignets, 0.0, 1.0)
    return v


def test_mains_levees_sont_actives():
    assert mains_actives(image(0.35))


def test_mains_basses_au_repos():
    assert not mains_actives(image(0.9))


def test_rien_detecte_est_au_repos():
    assert not mains_actives(np.zeros(DIM_IMAGE, np.float32))


RATIO_PORTRAIT = 608 / 1080  # largeur / hauteur du cadre 9:16 de l'acquisition


def image_portrait(y_poignets: float) -> np.ndarray:
    """Valeurs relevées sur le matériel réel : épaules y=0,28 et largeur 0,62 (fractions de la largeur)."""
    v = np.zeros(DIM_IMAGE, np.float32)
    for i, x in ((11, 0.80), (12, 0.18)):
        v[i * 4 : i * 4 + 4] = (x, 0.281, 0.0, 1.0)
    for i in (15, 16):
        v[i * 4 : i * 4 + 4] = (0.5, y_poignets, 0.0, 1.0)
    return v


def test_cadre_portrait_mains_baissees_au_repos():
    """Poignets à y=0,78 : la limite doit être à 0,70 (et non 1,03) une fois la largeur ramenée en hauteur."""
    assert not mains_actives(image_portrait(0.78), ratio=RATIO_PORTRAIT)


def test_cadre_portrait_mains_levees_actives():
    assert mains_actives(image_portrait(0.45), ratio=RATIO_PORTRAIT)


def test_sans_ratio_le_comportement_historique_est_conserve():
    """Les points enregistrés sans taille d'image (ratio 1) gardent la règle d'origine."""
    assert mains_actives(image_portrait(0.78))


def flux(pattern):
    """'..XXXX..' -> images : X = mains levées, . = repos."""
    return [image(0.35 if c == "X" else 0.9) for c in pattern]


def segments(pattern, **kw):
    seg = Segmenteur(images_debut=2, images_fin=3, longueur_min=4, **kw)
    sortis = []
    for n, im in enumerate(flux(pattern)):
        s = seg.pousser(n, im)
        if s:
            sortis.append(s)
    return sortis


def test_un_geste_donne_un_segment_avec_ses_bornes():
    (s,) = segments("....XXXXXXXX.......")
    assert s.premiere_image == 4
    assert s.derniere_image == 11
    assert s.points.shape == (8, DIM_IMAGE)


def test_geste_trop_court_ignore():
    assert segments("....XX.......") == []


def test_micro_pause_ne_coupe_pas_le_geste():
    (s,) = segments("..XXXX.XXXX......")
    assert (s.premiere_image, s.derniere_image) == (2, 10)


def test_deux_gestes_separes_par_une_pause_longue():
    assert len(segments("XXXXXX.....XXXXXX.....")) == 2


def test_geste_en_cours_a_la_fin_du_flux_est_rendu_par_vider():
    seg = Segmenteur(images_debut=2, images_fin=3, longueur_min=4)
    for n, im in enumerate(flux("..XXXXXX")):
        assert seg.pousser(n, im) is None
    s = seg.vider()
    assert s is not None and s.premiere_image == 2


def test_en_geste_indique_le_signeur_actif():
    seg = Segmenteur(images_debut=2, images_fin=3, longueur_min=4)
    etats = [seg.en_geste for n, im in enumerate(flux("..XXXX")) if seg.pousser(n, im) is None or True]
    assert etats[-1] is True and etats[0] is False


def test_reglages_par_defaut_adaptes_a_15_images_par_seconde():
    seg = Segmenteur()
    assert seg.longueur_min == 8   # un « merci » rapide dure 10 à 20 images : ne pas l'ignorer
    assert seg.images_fin == 5     # ~0,33 s au repos suffit à clore un signe
