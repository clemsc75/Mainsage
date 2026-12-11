"""ACQ-04 : boucle fermée simulée (caméra qui tourne vers un signeur fixe), sans oscillation."""

from acquisition.config import Settings
from acquisition.framing import Box
from acquisition.ptz import FakePtzController
from acquisition.tracking import PtzTracker

L, H, DT = 1920, 1080, 0.1
VITESSE_MAX = 0.8  # fraction de demi-largeur d'image balayée par seconde à pleine vitesse


def _simuler(signeur_x: float, etapes: int = 150):
    reglages = Settings.from_env({"ACQ_SOURCE": "x"})  # gains par défaut de l'application
    ptz = FakePtzController()
    suiveur = PtzTracker(ptz, reglages.pid_pan, reglages.pid_tilt)
    decalage = signeur_x  # écart signeur - centre, en demi-largeurs d'image
    ecarts, commandes = [], []
    for _ in range(etapes):
        cx = L / 2 + decalage * L / 2
        suiveur.track(Box(int(cx - 50), 440, 100, 200), L, H, DT)
        pan, _ = ptz.commands[-1]
        decalage -= pan * VITESSE_MAX * DT
        ecarts.append(decalage)
        commandes.append(pan)
    return ecarts, commandes


def test_le_pid_amene_le_signeur_dans_la_zone_morte():
    ecarts, _ = _simuler(0.8)
    assert abs(ecarts[-1]) <= 0.08


def test_pas_de_depassement_important():
    ecarts, _ = _simuler(0.8)
    assert min(ecarts) > -0.25  # dépasse au plus de 0,25 demi-largeur de l'autre côté


def test_la_camera_finit_par_s_immobiliser():
    _, commandes = _simuler(0.6)
    assert all(c == 0.0 for c in commandes[-20:])
