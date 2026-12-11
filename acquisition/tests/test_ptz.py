"""Interface PtzController et faux contrôleur (section 8 du cahier des charges)."""

import pytest

from acquisition.errors import PtzError
from acquisition.ptz import FakePtzController, PtzController


def test_le_faux_note_les_commandes():
    ptz = FakePtzController()
    ptz.move(0.5, -0.2)
    ptz.stop()
    assert ptz.commands == [(0.5, -0.2)] and ptz.stops == 1


def test_le_faux_est_un_controleur():
    assert isinstance(FakePtzController(), PtzController)


@pytest.mark.parametrize("pan,tilt", [(1.1, 0), (0, -1.1), (float("nan"), 0)])
def test_vitesse_hors_bornes_refusee(pan, tilt):
    with pytest.raises(PtzError):
        FakePtzController().move(pan, tilt)
