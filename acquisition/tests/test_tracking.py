"""ACQ-04 : de la position du signeur à la commande pan/tilt."""

import pytest

from acquisition.framing import Box
from acquisition.pid import PidConfig
from acquisition.ptz import FakePtzController
from acquisition.tracking import PtzTracker

L, H = 1920, 1080
CFG = PidConfig(kp=1.0, ki=0.0, kd=0.0, dead_zone=0.05, output_limit=1.0, integral_limit=1.0)


class Horloge:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


def _suiveur(**kw) -> tuple[PtzTracker, FakePtzController]:
    ptz = FakePtzController()
    horloge = Horloge()
    suiveur = PtzTracker(ptz, pan=CFG, tilt=CFG, pulse_s=0.3, settle_s=0.7, clock=horloge, **kw)
    suiveur.horloge = horloge
    return suiveur, ptz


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
    suiveur.horloge.t += 1.5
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


def test_une_impulsion_puis_arret_puis_attente_avant_la_mesure_suivante():
    """Boucle lente : la caméra bouge pendant l'impulsion, s'arrête, et on attend que l'image rattrape
    le mouvement avant de décider à nouveau (sinon la latence du flux fait osciller)."""
    suiveur, ptz = _suiveur()
    droite = Box(1500, 440, 100, 200)
    suiveur.track(droite, L, H, dt=0.1)
    assert len(ptz.commands) == 1 and ptz.stops == 0
    suiveur.horloge.t += 0.1
    suiveur.track(droite, L, H, dt=0.1)             # encore dans l'impulsion : rien de neuf
    assert len(ptz.commands) == 1 and ptz.stops == 0
    suiveur.horloge.t += 0.3
    suiveur.track(droite, L, H, dt=0.1)             # fin de l'impulsion : arrêt
    assert len(ptz.commands) == 1 and ptz.stops == 1
    suiveur.horloge.t += 0.3
    suiveur.track(droite, L, H, dt=0.1)             # pause d'attente : on ignore l'image
    assert len(ptz.commands) == 1 and ptz.stops == 1
    suiveur.horloge.t += 0.5
    suiveur.track(droite, L, H, dt=0.1)             # attente finie : nouvelle impulsion
    assert len(ptz.commands) == 2


def test_signeur_perdu_pendant_l_impulsion_arrete_aussitot():
    suiveur, ptz = _suiveur()
    suiveur.track(Box(1500, 440, 100, 200), L, H, dt=0.1)
    suiveur.horloge.t += 0.1
    suiveur.track(None, L, H, dt=0.1)
    assert ptz.stops == 1


def test_chaque_decision_est_journalisee(caplog):
    import logging

    suiveur, _ = _suiveur()
    with caplog.at_level(logging.INFO, logger="acquisition.tracking"):
        suiveur.track(Box(1500, 440, 100, 200), L, H, dt=0.1)
    assert any("ex=" in r.getMessage() and "pan=" in r.getMessage() for r in caplog.records)


def test_tete_hors_champ_monte_la_camera_sans_ecart_vertical_mesure():
    """Debout vite : on ne voit que le bassin, centré verticalement. Il faut quand même monter."""
    ptz = FakePtzController()
    suiveur = PtzTracker(ptz, PidConfig(0.5, 0, 0, 0.2, 0.4, 0.5), PidConfig(0.5, 0, 0, 0.3, 0.4, 0.5),
                         pulse_s=0.3, settle_s=1.3, clock=lambda: 0.0)
    suiveur.track(Box(900, 440, 120, 200, tete_hors_champ=True), 1920, 1080, 0.1)
    assert ptz.commands and ptz.commands[-1][1] > 0  # tilt vers le haut


# --- recherche après sortie du champ (ACQ-04) : debout vite, MediaPipe ne voit plus personne pendant plusieurs secondes ---

def _sortie(suiveur, boite):
    suiveur.track(boite, L, H, 0.1)  # vu au bord : la caméra suit (impulsion)
    suiveur.horloge.t += 2.0         # pause passée, l'image est fraîche
    suiveur.track(boite, L, H, 0.1)  # toujours au bord : il sort vraiment du champ
    suiveur.horloge.t += 1.0
    suiveur.track(None, L, H, 0.1)   # puis perdu


def test_perdu_apres_une_sortie_par_le_haut_la_camera_monte():
    suiveur, ptz = _suiveur(search_pulses=3)
    _sortie(suiveur, Box(900, 0, 120, 300))
    assert ptz.commands[-1][1] > 0


def test_perdu_apres_une_sortie_a_gauche_la_camera_tourne_a_gauche():
    suiveur, ptz = _suiveur(search_pulses=3)
    _sortie(suiveur, Box(0, 400, 200, 300))
    assert ptz.commands[-1][0] < 0


def test_perdu_au_centre_la_camera_s_arrete():
    suiveur, ptz = _suiveur(search_pulses=3)
    _sortie(suiveur, Box(900, 400, 120, 300))
    assert ptz.commands == [] or ptz.commands[-1] == (0.0, 0.0) or ptz.stops


def test_la_recherche_s_arrete_apres_le_nombre_d_impulsions_prevu():
    suiveur, ptz = _suiveur(search_pulses=2)
    suiveur.track(Box(900, 0, 120, 300), L, H, 0.1)
    suiveur.horloge.t += 2.0
    suiveur.track(Box(900, 0, 120, 300), L, H, 0.1)
    avant = len(ptz.commands)
    for _ in range(10):
        suiveur.horloge.t += 3.0
        suiveur.track(None, L, H, 0.1)
    assert len(ptz.commands) - avant == 2


def test_la_recherche_respecte_la_cadence_impulsion_pause():
    suiveur, ptz = _suiveur(search_pulses=3)
    _sortie(suiveur, Box(900, 0, 120, 300))
    n = len(ptz.commands)
    suiveur.horloge.t += 0.1
    suiveur.track(None, L, H, 0.1)  # trop tôt : on laisse la caméra finir son pas
    assert len(ptz.commands) == n


def test_la_recherche_est_reinitialisee_quand_la_personne_revient():
    suiveur, ptz = _suiveur(search_pulses=1)
    _sortie(suiveur, Box(900, 0, 120, 300))
    suiveur.horloge.t += 5
    suiveur.track(Box(900, 400, 120, 300), L, H, 0.1)
    _sortie(suiveur, Box(900, 0, 120, 300))
    assert len(ptz.commands) >= 2


def test_recherche_desactivee_par_defaut_a_zero_impulsion():
    suiveur, ptz = _suiveur(search_pulses=0)
    suiveur.track(Box(900, 0, 120, 300), L, H, 0.1)
    avant = len(ptz.commands)
    suiveur.horloge.t += 3.0
    suiveur.track(None, L, H, 0.1)
    assert len(ptz.commands) == avant


# --- 0.2.1 : la caméra ne part plus de côté au lancement (position périmée après une impulsion) ---

def test_vu_au_bord_puis_perdu_apres_l_impulsion_pas_de_recherche():
    """Au lancement le signeur est au bord : la caméra pivote vers lui. Si la détection se perd ensuite, il est
    probablement au centre maintenant : partir vers le bord d'avant l'éloignerait de lui."""
    suiveur, ptz = _suiveur(search_pulses=3)
    suiveur.track(Box(1500, 400, 420, 300), L, H, 0.1)
    n = len(ptz.commands)
    for _ in range(5):
        suiveur.horloge.t += 2.0
        suiveur.track(None, L, H, 0.1)
    assert len(ptz.commands) == n


def test_une_boite_retenue_par_le_lissage_ne_declenche_pas_d_impulsion():
    suiveur, ptz = _suiveur()
    suiveur.track(Box(1500, 400, 100, 300), L, H, 0.1)
    n = len(ptz.commands)
    suiveur.horloge.t += 2.0
    suiveur.track(Box(1500, 400, 100, 300, maintenue=True), L, H, 0.1)  # position d'avant le mouvement
    assert len(ptz.commands) == n


def test_une_boite_retenue_n_enregistre_pas_de_bord_de_sortie():
    suiveur, ptz = _suiveur(search_pulses=3)
    suiveur.track(Box(1500, 400, 100, 300, maintenue=True), L, H, 0.1)
    suiveur.horloge.t += 2.0
    suiveur.track(None, L, H, 0.1)
    assert ptz.commands == []


def test_l_impulsion_s_arrete_meme_quand_la_boite_est_retenue():
    suiveur, ptz = _suiveur()
    suiveur.track(Box(1500, 400, 100, 300), L, H, 0.1)
    suiveur.horloge.t += 0.5  # fin d'impulsion dépassée
    suiveur.track(Box(1500, 400, 100, 300, maintenue=True), L, H, 0.1)
    assert ptz.stops == 1


def test_image_pendant_la_pause_ne_compte_pas_comme_deuxieme_vue_au_bord():
    """Pendant la pause l'image montre encore la scène d'avant l'impulsion."""
    suiveur, ptz = _suiveur(search_pulses=3)
    suiveur.track(Box(900, 0, 120, 300), L, H, 0.1)  # bord vu : impulsion
    suiveur.horloge.t += 0.1
    suiveur.track(Box(900, 0, 120, 300), L, H, 0.1)  # image d'avant, pendant la pause : ignorée
    suiveur.horloge.t += 3.0
    suiveur.track(None, L, H, 0.1)
    assert len(ptz.commands) == 1


# --- période de grâce au démarrage ---

def _suiveur_grace(grace, **kw):
    ptz = FakePtzController()
    horloge = Horloge()
    suiveur = PtzTracker(ptz, pan=CFG, tilt=CFG, pulse_s=0.3, settle_s=0.7, clock=horloge,
                         startup_grace_s=grace, **kw)
    suiveur.horloge = horloge
    return suiveur, ptz


def test_aucun_mouvement_pendant_la_periode_de_grace():
    suiveur, ptz = _suiveur_grace(3.0)
    suiveur.track(Box(1500, 400, 100, 300), L, H, 0.1)
    suiveur.horloge.t += 2.9
    suiveur.track(Box(1500, 400, 100, 300), L, H, 0.1)
    assert ptz.commands == []


def test_le_suivi_demarre_apres_la_periode_de_grace():
    suiveur, ptz = _suiveur_grace(3.0)
    suiveur.track(Box(1500, 400, 100, 300), L, H, 0.1)
    suiveur.horloge.t += 3.1
    suiveur.track(Box(1500, 400, 100, 300), L, H, 0.1)
    assert ptz.commands and ptz.commands[-1][0] > 0


def test_la_grace_court_depuis_la_premiere_image_pas_depuis_la_construction():
    suiveur, ptz = _suiveur_grace(3.0)
    suiveur.horloge.t += 60.0  # chargement du modèle
    suiveur.track(Box(1500, 400, 100, 300), L, H, 0.1)
    assert ptz.commands == []


def test_une_detection_au_bord_pendant_la_grace_ne_declenche_pas_de_recherche():
    suiveur, ptz = _suiveur_grace(3.0, search_pulses=3)
    suiveur.track(Box(1500, 400, 420, 300), L, H, 0.1)
    suiveur.horloge.t += 1.0
    suiveur.track(None, L, H, 0.1)
    suiveur.horloge.t += 3.0
    suiveur.track(None, L, H, 0.1)
    assert ptz.commands == []


def test_signeur_trop_proche_qui_remplit_l_image_n_est_pas_en_train_de_sortir():
    """Test réel : trop près, la boîte touche les deux bords. Ce n'est pas une sortie, pas de recherche latérale."""
    suiveur, ptz = _suiveur(search_pulses=3)
    _sortie(suiveur, Box(0, 300, L, 500))
    assert all(pan == 0 for pan, _ in ptz.commands)
