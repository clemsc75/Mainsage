"""ACQ-03/04 : maintien et lissage de la boîte du signeur entre les images."""

import pytest

from acquisition.errors import ConfigError
from acquisition.framing import Box
from acquisition.smoothing import BoxSmoother


def test_premiere_boite_inchangee():
    assert BoxSmoother(alpha=0.5, hold_frames=3).update(Box(100, 100, 200, 300)) == Box(100, 100, 200, 300)


def test_lissage_exponentiel():
    lisseur = BoxSmoother(alpha=0.5, hold_frames=3)
    lisseur.update(Box(100, 100, 200, 300))
    assert lisseur.update(Box(200, 100, 200, 300)) == Box(150, 100, 200, 300)


def test_alpha_un_suit_la_detection_sans_lissage():
    lisseur = BoxSmoother(alpha=1.0, hold_frames=3)
    lisseur.update(Box(0, 0, 10, 10))
    assert lisseur.update(Box(50, 50, 20, 20)) == Box(50, 50, 20, 20)


def test_maintient_la_derniere_boite_pendant_les_trous_de_detection():
    lisseur = BoxSmoother(alpha=0.5, hold_frames=2)
    b = lisseur.update(Box(100, 100, 200, 300))
    assert lisseur.update(None) == b
    assert lisseur.update(None) == b


def test_apres_le_maintien_le_signeur_est_considere_absent():
    lisseur = BoxSmoother(alpha=0.5, hold_frames=2)
    lisseur.update(Box(100, 100, 200, 300))
    lisseur.update(None)
    lisseur.update(None)
    assert lisseur.update(None) is None


def test_un_nouveau_signeur_apres_une_absence_repart_sans_lissage():
    lisseur = BoxSmoother(alpha=0.5, hold_frames=1)
    lisseur.update(Box(100, 100, 200, 300))
    lisseur.update(None)
    lisseur.update(None)
    assert lisseur.update(Box(900, 50, 100, 100)) == Box(900, 50, 100, 100)


def test_la_detection_remet_le_compteur_de_maintien_a_zero():
    lisseur = BoxSmoother(alpha=1.0, hold_frames=1)
    lisseur.update(Box(1, 1, 10, 10))
    lisseur.update(None)
    lisseur.update(Box(2, 2, 10, 10))
    assert lisseur.update(None) == Box(2, 2, 10, 10)


@pytest.mark.parametrize("alpha,hold", [(0, 3), (1.5, 3), (0.5, -1)])
def test_parametres_invalides_refuses(alpha, hold):
    with pytest.raises(ConfigError):
        BoxSmoother(alpha=alpha, hold_frames=hold)


def test_le_drapeau_tete_hors_champ_suit_la_derniere_mesure():
    lisseur = BoxSmoother(alpha=0.5, hold_frames=2)
    assert not lisseur.update(Box(0, 0, 10, 10)).tete_hors_champ
    assert lisseur.update(Box(0, 0, 10, 10, tete_hors_champ=True)).tete_hors_champ
    assert lisseur.update(None).tete_hors_champ  # maintien : le drapeau reste
    assert not lisseur.update(Box(0, 0, 10, 10)).tete_hors_champ


def test_la_boite_maintenue_est_marquee_et_la_boite_mesuree_ne_l_est_pas():
    lisseur = BoxSmoother(alpha=0.5, hold_frames=2)
    assert not lisseur.update(Box(100, 100, 200, 300)).maintenue
    assert lisseur.update(None).maintenue
    assert not lisseur.update(Box(100, 100, 200, 300)).maintenue
