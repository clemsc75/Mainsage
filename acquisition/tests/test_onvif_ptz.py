"""ACQ-04 : commandes pan/tilt ONVIF (service PTZ) avec un faux transport SOAP."""

import pytest

from acquisition.errors import PtzError
from acquisition.onvif_ptz import OnvifPtzController, charger_client_onvif


class Appels:
    def __init__(self, erreur=None):
        self.liste, self._erreur = [], erreur

    def __call__(self, chemin, espace, operation, corps=""):
        if self._erreur:
            raise self._erreur
        self.liste.append((chemin, espace, operation, corps))


def test_move_envoie_continuous_move_avec_les_vitesses():
    appels = Appels()
    OnvifPtzController(appels, "/onvif/ptz", "Profile1").move(0.5, -0.25)
    chemin, espace, operation, corps = appels.liste[0]
    assert (chemin, espace, operation) == ("/onvif/ptz", "tptz", "ContinuousMove")
    assert "<ProfileToken>Profile1</ProfileToken>" in corps
    assert 'x="0.5"' in corps and 'y="-0.25"' in corps
    assert "<Timeout>" in corps  # la caméra s'arrête seule si la liaison tombe


def test_stop_arrete_le_pan_tilt():
    appels = Appels()
    OnvifPtzController(appels, "/onvif/ptz", "Profile1").stop()
    assert appels.liste[0][2] == "Stop"
    assert "<PanTilt>true</PanTilt>" in appels.liste[0][3]


def test_le_jeton_de_profil_est_echappe():
    appels = Appels()
    OnvifPtzController(appels, "/p", "a<b>&").move(0, 0)
    assert "a&lt;b&gt;&amp;" in appels.liste[0][3]


def test_vitesse_invalide_refusee_avant_tout_envoi():
    appels = Appels()
    with pytest.raises(PtzError):
        OnvifPtzController(appels, "/p", "P").move(2.0, 0)
    assert appels.liste == []


def test_erreur_onvif_devient_une_ptz_error():
    erreur = charger_client_onvif().ErreurOnvif("refus")
    with pytest.raises(PtzError, match="refus"):
        OnvifPtzController(Appels(erreur), "/p", "P").move(0.1, 0.1)
