"""ACQ-04 : de la position du signeur à la commande pan/tilt."""

import pytest

from acquisition.framing import Box
from acquisition.pid import PidConfig
from acquisition.ptz import FakePtzController
from acquisition.tracking import PtzTracker

L, H = 1920, 1080
CFG = PidConfig(kp=1.0, ki=0.0, kd=0.0, dead_zone=0.05, output_limit=1.0, integral_limit=1.0)


def _suiveur(**kw) -> tuple[PtzTracker, FakePtzController]:
    ptz = FakePtzController()
    return PtzTracker(ptz, pan=CFG, tilt=CFG, **kw), ptz


def test_signeur_a_droite_fait_tourner_vers_la_droite():
    suiveur, ptz = _suiveur()
    suiveur.track(Box(1500, 440, 100, 200), L, H, dt=0.1)
    pan, _ = ptz.commands[-1]
    assert pan > 0


def test_signeur_en_haut_fait_monter_la_camera():
    suiveur, ptz = _suiveur()
    suiveur.track(Box(910, 0, 100, 200), L, H, dt=0.1)
    _, tilt = ptz.commands[-1]
    assert tilt > 0  # ONVIF : tilt positif = vers le haut


def test_signeur_centre_ne_bouge_pas():
    suiveur, ptz = _suiveur()
    suiveur.track(Box(910, 440, 100, 200), L, H, dt=0.1)
    assert ptz.commands == [] and ptz.stops == 0


def test_entree_dans_la_zone_morte_envoie_un_vrai_arret():
    """Un ContinuousMove à vitesse nulle n'arrête pas toujours la caméra : il faut Stop."""
    suiveur, ptz = _suiveur()
    suiveur.track(Box(1500, 440, 100, 200), L, H, dt=0.1)
    suiveur.track(Box(910, 440, 100, 200), L, H, dt=0.1)
    assert ptz.stops == 1 and (0.0, 0.0) not in ptz.commands


def test_signeur_absent_arrete_la_camera():
    suiveur, ptz = _suiveur()
    suiveur.track(Box(1500, 440, 100, 200), L, H, dt=0.1)
    suiveur.track(None, L, H, dt=0.1)
    assert ptz.stops == 1


def test_arret_n_est_pas_repete_sans_mouvement():
    suiveur, ptz = _suiveur()
    suiveur.track(None, L, H, dt=0.1)
    suiveur.track(None, L, H, dt=0.1)
    assert ptz.stops == 0


def test_desactive_n_envoie_rien():
    suiveur, ptz = _suiveur(enabled=False)
    suiveur.track(Box(1500, 440, 100, 200), L, H, dt=0.1)
    assert ptz.commands == [] and ptz.stops == 0


def test_commande_bornee():
    suiveur, ptz = _suiveur()
    suiveur.track(Box(1800, 900, 100, 100), L, H, dt=0.1)
    pan, tilt = ptz.commands[-1]
    assert abs(pan) <= 1.0 and abs(tilt) <= 1.0


def test_tilt_desactive_ne_commande_que_le_pan():
    suiveur, ptz = _suiveur(tilt_enabled=False)
    suiveur.track(Box(1500, 0, 100, 200), L, H, dt=0.1)
    pan, tilt = ptz.commands[-1]
    assert pan > 0 and tilt == 0.0
