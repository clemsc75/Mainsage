"""Mode manuel : le signeur lance chaque exemple, relit le clip, le garde ou le refait."""
import pytest

from lsf_engine.enregistrement.consignes import plan_consignes
from lsf_engine.enregistrement.guide import Guide, Phase


def guide(n=2):
    return Guide("bonjour", plan_consignes("bonjour", 0, n), preparation=3.0, duree=3.0, manuel=True)


def test_attend_indefiniment_le_signeur_au_depart():
    g = guide()
    assert g.avancer(0.0).phase is Phase.ATTENTE
    e = g.avancer(10_000.0)
    assert e.phase is Phase.ATTENTE and e.index == 0 and "lentement" in e.consigne.texte


def test_le_decompte_ne_demarre_qu_apres_lancer():
    g = guide()
    g.avancer(0.0)
    g.lancer(50.0)
    e = g.avancer(50.0)
    assert e.phase is Phase.PREPARATION and e.restant == pytest.approx(3.0)
    assert g.avancer(53.0).debut_capture


def test_lancer_hors_attente_est_sans_effet():
    g = guide()
    g.avancer(0.0)
    g.lancer(1.0)
    g.lancer(2.0)
    assert g.avancer(2.0).restant == pytest.approx(2.0)


def test_apres_la_capture_on_passe_en_relecture_sans_pause_automatique():
    g = guide()
    g.avancer(0.0)
    g.lancer(0.0)
    g.avancer(3.0)
    e = g.avancer(6.0)
    assert e.phase is Phase.RELECTURE and e.fin_capture
    assert g.avancer(9999.0).phase is Phase.RELECTURE


def test_garder_passe_a_l_exemple_suivant_en_attente():
    g = guide()
    g.avancer(0.0)
    g.lancer(0.0)
    g.avancer(6.0)
    g.garder()
    e = g.avancer(7.0)
    assert e.phase is Phase.ATTENTE and e.index == 1


def test_refaire_revient_sur_le_meme_exemple():
    g = guide()
    g.avancer(0.0)
    g.lancer(0.0)
    g.avancer(6.0)
    g.refaire()
    e = g.avancer(7.0)
    assert e.phase is Phase.ATTENTE and e.index == 0


def test_garder_le_dernier_termine():
    g = guide(1)
    g.avancer(0.0)
    g.lancer(0.0)
    g.avancer(6.0)
    g.garder()
    assert g.avancer(7.0).phase is Phase.TERMINE


def test_garder_et_refaire_hors_relecture_sont_sans_effet():
    g = guide()
    g.avancer(0.0)
    g.garder()
    g.refaire()
    assert g.avancer(1.0).phase is Phase.ATTENTE and g.avancer(1.0).index == 0
