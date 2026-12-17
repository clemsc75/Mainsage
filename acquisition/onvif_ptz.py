"""ACQ-04 : contrôleur pan/tilt ONVIF.

Réutilise le client SOAP de `tools/wansview-hotspot/outils/onvif-camera.py`
(jeton WS-Security, horloge de la caméra, limites de taille) au lieu de le dupliquer.
Les commandes ContinuousMove portent un délai : si la liaison tombe, la caméra s'arrête seule.
"""

import importlib.util
from pathlib import Path
from typing import Callable
from xml.sax.saxutils import escape

from .errors import PtzError
from .ptz import PtzController, valider_vitesse

ESPACE_PTZ = "http://www.onvif.org/ver20/ptz/wsdl"
ESPACE_SCHEMA = "http://www.onvif.org/ver10/schema"
DELAI_SECURITE = "PT1S"
_CHEMIN_OUTIL = Path(__file__).resolve().parent.parent / "tools/wansview-hotspot/outils/onvif-camera.py"
_module = None


def charger_client_onvif():
    """Charge l'outil ONVIF (nom de fichier avec un tiret : import par chemin) et déclare l'espace PTZ."""
    global _module
    if _module is None:
        spec = importlib.util.spec_from_file_location("onvif_camera", _CHEMIN_OUTIL)
        _module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_module)
        _module.NS.setdefault("tptz", ESPACE_PTZ)
    return _module


class OnvifPtzController(PtzController):
    """Contrôle pan/tilt d'une caméra ONVIF par requêtes SOAP (ContinuousMove et Stop)."""
    def __init__(self, call: Callable[..., object], ptz_path: str, profile_token: str):
        self._call = call
        self._chemin = ptz_path
        self._profil = escape(profile_token)

    def _envoyer(self, operation: str, corps: str) -> None:
        erreur_onvif = charger_client_onvif().ErreurOnvif
        try:
            self._call(self._chemin, "tptz", operation, f"<ProfileToken>{self._profil}</ProfileToken>{corps}")
        except erreur_onvif as exc:
            raise PtzError(str(exc)) from exc

    def move(self, pan: float, tilt: float) -> None:
        """Lance un mouvement continu à la vitesse donnée (de -1 à 1 par axe)."""
        valider_vitesse(pan, tilt)
        vitesse = f'<Velocity><PanTilt x="{pan:g}" y="{tilt:g}" xmlns="{ESPACE_SCHEMA}"/></Velocity>'
        self._envoyer("ContinuousMove", f"{vitesse}<Timeout>{DELAI_SECURITE}</Timeout>")

    def home(self) -> None:
        """Position de base de la caméra ; à défaut, centre absolu (pan 0, tilt 0)."""
        try:
            self._envoyer("GotoHomePosition", "")
        except PtzError:
            self._envoyer("AbsoluteMove", f'<Position><PanTilt x="0" y="0" xmlns="{ESPACE_SCHEMA}"/></Position>')

    def stop(self) -> None:
        """Arrête le mouvement de la caméra."""
        self._envoyer("Stop", "<PanTilt>true</PanTilt><Zoom>false</Zoom>")


def connecter(hote: str, port: int, utilisateur: str, mot_de_passe: str, client=None) -> OnvifPtzController:
    """Découvre le service PTZ et le premier profil de la caméra.

    La Wansview Q5 n'annonce son service PTZ que pour la catégorie « All » (constaté le 2026-12-11).
    """
    onvif = charger_client_onvif()
    client = client or onvif.ClientOnvif(hote, port, utilisateur, mot_de_passe)
    try:
        client.synchroniser_horloge()
        capacites = client.appeler(onvif.CHEMIN_SERVICE, "tds", "GetCapabilities", "<Category>All</Category>")
        adresse = capacites.findtext(".//tt:PTZ/tt:XAddr", namespaces=onvif.NS)
        if not adresse:
            raise PtzError("la caméra n'annonce pas de service PTZ")
        chemin = onvif.urlsplit(adresse).path
        profils = client.profils(client.chemin_media())
    except onvif.ErreurOnvif as exc:
        raise PtzError(str(exc)) from exc
    return OnvifPtzController(client.appeler, chemin, profils[0].jeton)
