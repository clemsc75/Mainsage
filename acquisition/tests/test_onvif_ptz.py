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


class _FauxClient:
    """Imite la Q5 : le service PTZ n'est annoncé que pour la catégorie All."""

    def __init__(self, onvif):
        import xml.etree.ElementTree as ET

        self._ET, self._onvif, self.categories = ET, onvif, []
        self.appels_ptz: list[str] = []

    def synchroniser_horloge(self):
        return None

    def chemin_media(self):
        return "/onvif/device_service"

    def profils(self, chemin):
        return [type("P", (), {"jeton": "Profile1"})()]

    def appeler(self, chemin, espace, operation, corps=""):
        ns = self._onvif.NS["tt"]
        if operation == "GetCapabilities":
            self.categories.append(corps)
            ptz = (f'<tt:PTZ xmlns:tt="{ns}"><tt:XAddr>http://10.42.0.59:8899/onvif/device_service</tt:XAddr></tt:PTZ>'
                   if "All" in corps else "")
            return self._ET.fromstring(f"<Capabilities>{ptz}</Capabilities>")
        self.appels_ptz.append(operation)


def test_connecter_demande_toutes_les_categories_car_la_q5_ne_repond_pas_a_ptz_seul():
    from acquisition.onvif_ptz import connecter

    faux = _FauxClient(charger_client_onvif())
    ptz = connecter("10.42.0.59", 8899, "u", "p", client=faux)
    assert "<Category>All</Category>" in faux.categories[0]
    ptz.move(0.1, 0)
    assert faux.appels_ptz == ["ContinuousMove"]


def test_connecter_sans_service_ptz_leve_une_ptz_error():
    from acquisition.onvif_ptz import connecter

    class SansPtz(_FauxClient):
        def appeler(self, chemin, espace, operation, corps=""):
            return self._ET.fromstring("<Capabilities/>")

    with pytest.raises(PtzError, match="PTZ"):
        connecter("10.42.0.59", 8899, "u", "p", client=SansPtz(charger_client_onvif()))


def test_home_demande_la_position_de_base():
    appels = Appels()
    OnvifPtzController(appels, "/p", "Profile1").home()
    assert appels.liste[0][2] == "GotoHomePosition"
    assert "<ProfileToken>Profile1</ProfileToken>" in appels.liste[0][3]


def test_home_se_rabat_sur_un_deplacement_absolu_au_centre():
    class SansHome(Appels):
        def __call__(self, chemin, espace, operation, corps=""):
            if operation == "GotoHomePosition":
                raise charger_client_onvif().ErreurOnvif("non supporté")
            super().__call__(chemin, espace, operation, corps)

    appels = SansHome()
    OnvifPtzController(appels, "/p", "P").home()
    assert appels.liste[0][2] == "AbsoluteMove"
    assert 'x="0" y="0"' in appels.liste[0][3]


def test_connecter_avec_camera_injoignable_leve_une_ptz_error_des_la_synchronisation_de_l_horloge():
    """Connexion refusée sur le port 8899 : l'erreur réseau d'ONVIF devient une PtzError, pas un plantage."""
    from acquisition.onvif_ptz import connecter

    onvif = charger_client_onvif()

    class Injoignable(_FauxClient):
        def synchroniser_horloge(self):
            raise onvif.ErreurReseau("caméra injoignable sur 10.42.0.59:8899")

    with pytest.raises(PtzError, match="injoignable"):
        connecter("10.42.0.59", 8899, "u", "p", client=Injoignable(onvif))
