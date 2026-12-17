"""ACQ-04 : boucle fermée simulée avec la latence du flux, sans emballement ni oscillation.

Le retard de l'image (1 à 2 s mesuré sur la vraie caméra le 2026-12-11) déstabilise un gain trop fort :
avec des impulsions de 1 s de cycle et un gain de 0,6, la caméra a balayé la pièce.
"""

import pytest

from acquisition.config import Settings
from acquisition.framing import Box
from acquisition.pid import PidConfig
from acquisition.ptz import PtzController
from acquisition.tracking import PtzTracker

L, H, DT = 1920, 1080, 0.1
LATENCE_IMAGES = 13  # 1,3 s : image ffmpeg (~0,6 s) + ordre ONVIF (~0,5 s) + inertie, mesuré le 2026-12-11


class PlanteCamera(PtzController):
    """Caméra simulée : tourne à la vitesse commandée jusqu'au Stop (vitesse en demi-largeurs par seconde)."""

    def __init__(self, vitesse_max: float, quantifiee: bool = False):
        """quantifiee : la Q5 tourne à vitesse fixe dès que l'ordre est non nul, quelle qu'en soit la valeur."""
        self.vitesse_max, self.quantifiee, self.v = vitesse_max, quantifiee, 0.0

    def move(self, pan, tilt):
        self.v = (self.vitesse_max if pan > 0 else -self.vitesse_max if pan < 0 else 0.0) if self.quantifiee \
            else pan * self.vitesse_max

    def stop(self):
        self.v = 0.0


def _simuler(reglages: PidConfig, vitesse_max: float, depart: float = 0.8, duree: float = 40.0,
             pulse: float | None = 0.3, attente: float | None = None, quantifiee: bool = False):
    """vitesse_max : demi-largeurs d'image balayées par seconde à pleine vitesse (inconnue sur la Q5)."""
    t = [0.0]
    attente = _defauts_attente() if attente is None else attente
    camera = PlanteCamera(vitesse_max, quantifiee)
    suiveur = PtzTracker(camera, reglages, reglages, pulse_s=pulse, settle_s=attente, clock=lambda: t[0])
    decalage = depart
    historique = [depart] * (LATENCE_IMAGES + 1)
    ecarts = []
    for _ in range(round(duree / DT)):
        vu = max(-1.0, min(1.0, historique[-1 - LATENCE_IMAGES]))  # l'image arrive en retard
        suiveur.track(Box(int(L / 2 + vu * L / 2 - 50), 440, 100, 200), L, H, DT)
        decalage -= camera.v * DT
        historique.append(decalage)
        ecarts.append(decalage)
        t[0] += DT
    return ecarts, camera


def _defauts() -> PidConfig:
    return Settings.from_env({"ACQ_SOURCE": "x"}).pid_pan


def _defauts_attente() -> float:
    return Settings.from_env({"ACQ_SOURCE": "x"}).ptz_settle


@pytest.mark.parametrize("vitesse_max", [2.0, 4.0, 8.0])
def test_les_reglages_par_defaut_amenent_le_signeur_dans_la_zone_morte(vitesse_max):
    ecarts, camera = _simuler(_defauts(), vitesse_max)
    assert abs(ecarts[-1]) <= _defauts().dead_zone
    assert camera.v == 0.0


@pytest.mark.parametrize("vitesse_max", [2.0, 4.0, 8.0])
def test_pas_de_depassement_important(vitesse_max):
    ecarts, _ = _simuler(_defauts(), vitesse_max)
    assert min(ecarts) > -0.8  # un seul dépassement, sans balayage


def test_la_latence_de_l_image_ne_fait_pas_diverger_la_boucle_lente():
    ecarts, _ = _simuler(_defauts(), 4.0)
    assert max(abs(e) for e in ecarts[-100:]) <= 0.15


def test_la_boucle_continue_en_continu_diverge_ce_qui_justifie_les_impulsions():
    """Sans pause d'attente ni impulsion (gain 1,2, caméra rapide, 2 s de latence), la boucle oscille."""
    fort = PidConfig(kp=1.2, ki=0, kd=0, dead_zone=0.05, output_limit=1.0, integral_limit=0.5)
    ecarts, _ = _simuler(fort, 4.0, pulse=None, attente=0.0)
    assert max(abs(e) for e in ecarts[-100:]) > 1.0


@pytest.mark.parametrize("vitesse_max", [0.5, 1.0, 1.5])
def test_camera_a_vitesse_fixe_et_image_en_retard_pas_de_balayage(vitesse_max):
    """Mesure du 2026-12-11 : la Q5 fait toujours le même pas, quel que soit l'ordre, et l'image a 2 s de retard."""
    ecarts, camera = _simuler(_defauts(), vitesse_max, duree=60.0, quantifiee=True)
    assert max(abs(e) for e in ecarts[-200:]) <= 2 * _defauts().dead_zone
    assert camera.v == 0.0


def test_tilt_pas_plus_grand_que_la_zone_morte_oscille_et_justifie_une_zone_morte_propre_au_tilt():
    """Journal du 2026-12-11 : un pas de tilt vaut ~0,43 (demi-hauteur d'image) ; avec la zone morte du pan
    (0,15), ey alterne entre -0,25 et +0,2 sans fin."""
    pan = PidConfig(kp=0.5, ki=0, kd=0, dead_zone=0.15, output_limit=0.4, integral_limit=0.5)
    ecarts, _ = _simuler(pan, 1.43, depart=0.25, quantifiee=True)
    traversees = sum(1 for a, b in zip(ecarts[:300], ecarts[1:300]) if a * b < 0)
    assert traversees >= 3  # la cible passe plusieurs fois de part et d'autre du centre


def test_zone_morte_du_tilt_par_defaut_arrete_l_oscillation():
    tilt = Settings.from_env({"ACQ_SOURCE": "x"}).pid_tilt
    for depart in (0.25, -0.25, 0.6):
        ecarts, camera = _simuler(tilt, 1.43, depart=depart, quantifiee=True)
        assert max(abs(e) for e in ecarts[-200:]) <= tilt.dead_zone
        assert camera.v == 0.0


def test_signeur_au_bord_au_lancement_puis_detection_perdue_la_camera_ne_s_eloigne_pas_de_lui():
    """Symptôme du 2026-12-14 : la caméra le centre, puis part instantanément sur le côté. L'image arrivant avec
    1,3 s de retard, le lissage retient une boîte d'avant le mouvement, et la recherche part vers son bord."""
    from acquisition.smoothing import BoxSmoother

    reglages = Settings.from_env({"ACQ_SOURCE": "x"})
    t = [0.0]
    camera = PlanteCamera(1.0, quantifiee=True)
    suiveur = PtzTracker(camera, reglages.pid_pan, reglages.pid_tilt, pulse_s=reglages.ptz_pulse,
                         settle_s=reglages.ptz_settle, search_pulses=reglages.search_pulses,
                         startup_grace_s=reglages.startup_grace, clock=lambda: t[0])
    lisseur = BoxSmoother(reglages.smoothing_alpha, reglages.hold_frames)
    decalage, historique, ecarts = 0.95, [0.95] * (LATENCE_IMAGES + 1), []
    for i in range(round(30.0 / DT)):
        vu = max(-1.0, min(1.0, historique[-1 - LATENCE_IMAGES]))
        perdu = 4.0 <= i * DT <= 9.0  # flou de mouvement : MediaPipe ne voit plus personne pendant 5 s
        boite = None if perdu else Box(int(L / 2 + vu * L / 2 - 150), 440, 300, 200)
        suiveur.track(lisseur.update(boite), L, H, DT)
        decalage -= camera.v * DT
        historique.append(decalage)
        ecarts.append(decalage)
        t[0] += DT
    assert min(ecarts) > -0.5
