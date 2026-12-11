"""ACQ-04 : boucle fermée simulée avec la latence du flux, sans emballement ni oscillation.

Le retard de l'image (~0,6 s avec MediaMTX et OpenCV) déstabilise un gain trop fort : avec un gain de 1,2
et une caméra rapide, la simulation diverge (c'est ce qui s'est vu sur la vraie caméra le 2026-12-11).
"""

import pytest

from acquisition.config import Settings
from acquisition.framing import Box
from acquisition.pid import PidConfig
from acquisition.ptz import FakePtzController
from acquisition.tracking import PtzTracker

L, H, DT = 1920, 1080, 0.1
LATENCE_IMAGES = 6  # 0,6 s


def _simuler(reglages: PidConfig, vitesse_max: float, depart: float = 0.8, etapes: int = 200):
    """vitesse_max : demi-largeurs d'image balayées par seconde à pleine vitesse (inconnue sur la Q5)."""
    ptz = FakePtzController()
    suiveur = PtzTracker(ptz, reglages, reglages)
    decalage = depart
    historique = [depart] * (LATENCE_IMAGES + 1)
    ecarts, commandes = [], []
    for _ in range(etapes):
        vu = max(-1.0, min(1.0, historique[-1 - LATENCE_IMAGES]))  # l'image arrive en retard
        avant = len(ptz.commands)
        suiveur.track(Box(int(L / 2 + vu * L / 2 - 50), 440, 100, 200), L, H, DT)
        pan = ptz.commands[-1][0] if len(ptz.commands) > avant else 0.0  # pas de commande : Stop, vitesse nulle
        decalage -= pan * vitesse_max * DT
        historique.append(decalage)
        ecarts.append(decalage)
        commandes.append(pan)
    return ecarts, commandes


def _defauts() -> PidConfig:
    return Settings.from_env({"ACQ_SOURCE": "x"}).pid_pan


@pytest.mark.parametrize("vitesse_max", [1.0, 2.0, 4.0])
def test_les_gains_par_defaut_amenent_le_signeur_dans_la_zone_morte(vitesse_max):
    ecarts, _ = _simuler(_defauts(), vitesse_max)
    assert abs(ecarts[-1]) <= _defauts().dead_zone


@pytest.mark.parametrize("vitesse_max", [1.0, 2.0, 4.0])
def test_les_gains_par_defaut_ne_depassent_pas_beaucoup(vitesse_max):
    ecarts, _ = _simuler(_defauts(), vitesse_max)
    assert min(ecarts) > -0.5


def test_la_camera_finit_par_s_immobiliser():
    _, commandes = _simuler(_defauts(), 2.0)
    assert all(c == 0.0 for c in commandes[-20:])


def test_un_gain_trop_fort_diverge_avec_la_latence_ce_qui_justifie_les_defauts():
    fort = PidConfig(kp=1.2, ki=0, kd=0, dead_zone=0.05, output_limit=1.0, integral_limit=0.5)
    ecarts, _ = _simuler(fort, 4.0)
    assert max(abs(e) for e in ecarts[-60:]) > 1.0
