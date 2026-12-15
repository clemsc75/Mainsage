"""ACQ-05 : présélection par seuil de différence avec la dernière image transmise."""

import numpy as np
import pytest

from acquisition.errors import ConfigError
from acquisition.selection import FrameSelector, difference_percent


def _gris(valeur: int) -> np.ndarray:
    return np.full((120, 160), valeur, np.uint8)


def test_images_identiques_ont_une_difference_nulle():
    assert difference_percent(_gris(100), _gris(100)) == 0.0


def test_noir_contre_blanc_donne_100_pourcent():
    assert difference_percent(_gris(0), _gris(255)) == pytest.approx(100.0)


def test_difference_ne_depend_pas_de_la_resolution():
    grande = np.full((480, 640), 255, np.uint8)
    assert difference_percent(_gris(0), grande) == pytest.approx(100.0)


def test_la_premiere_image_est_toujours_transmise():
    assert FrameSelector(threshold_percent=50).offer(_gris(10)) is True


def test_image_proche_de_la_derniere_transmise_est_rejetee():
    selecteur = FrameSelector(threshold_percent=10)
    selecteur.offer(_gris(100))
    assert selecteur.offer(_gris(105)) is False


def test_image_differente_est_transmise():
    selecteur = FrameSelector(threshold_percent=10)
    selecteur.offer(_gris(100))
    assert selecteur.offer(_gris(200)) is True


def test_la_comparaison_se_fait_avec_la_derniere_image_transmise_pas_la_precedente():
    selecteur = FrameSelector(threshold_percent=5)
    selecteur.offer(_gris(100))
    # Dérive lente : chaque pas fait ~2 %, mais le cumul dépasse 5 %.
    resultats = [selecteur.offer(_gris(100 + 5 * k)) for k in range(1, 5)]
    assert resultats == [False, False, True, False]


def test_le_seuil_est_reglable_a_chaud():
    selecteur = FrameSelector(threshold_percent=50)
    selecteur.offer(_gris(100))
    assert selecteur.offer(_gris(130)) is False
    selecteur.threshold_percent = 5
    assert selecteur.offer(_gris(130)) is True


@pytest.mark.parametrize("seuil", [-1, 101, float("nan")])
def test_seuil_hors_bornes_refuse(seuil):
    with pytest.raises(ConfigError):
        FrameSelector(threshold_percent=seuil)
