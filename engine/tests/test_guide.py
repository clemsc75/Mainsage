"""Déroulé guidé d'un mot : préparation, capture de 3 s à arrêt automatique, pause."""
import pytest

from lsf_engine.enregistrement.consignes import plan_consignes
from lsf_engine.enregistrement.guide import Guide, Phase
from lsf_engine.errors import ConfigurationError


def guide(n=2, **kw):
    return Guide("bonjour", plan_consignes("bonjour", 0, n), preparation=3.0, duree=3.0, pause=1.0, **kw)


def test_demarre_en_preparation_avec_la_premiere_consigne():
    g = guide()
    e = g.avancer(10.0)
    assert e.phase is Phase.PREPARATION
    assert e.index == 0 and e.total == 2
    assert "lentement" in e.consigne.texte
    assert e.restant == pytest.approx(3.0)


def test_decompte_de_preparation():
    g = guide()
    g.avancer(10.0)
    assert g.avancer(11.0).restant == pytest.approx(2.0)


def test_passe_en_capture_apres_la_preparation_et_le_signale_une_fois():
    g = guide()
    g.avancer(10.0)
    e = g.avancer(13.0)
    assert e.phase is Phase.CAPTURE and e.debut_capture
    assert not g.avancer(13.5).debut_capture


def test_la_capture_s_arrete_toute_seule_apres_3_secondes():
    g = guide()
    g.avancer(10.0)
    g.avancer(13.0)
    assert g.avancer(15.9).phase is Phase.CAPTURE
    e = g.avancer(16.0)
    assert e.phase is Phase.PAUSE and e.fin_capture
    assert not g.avancer(16.2).fin_capture


def test_enchaine_sur_la_consigne_suivante_puis_termine():
    g = guide()
    g.avancer(10.0)
    g.avancer(13.0)
    g.avancer(16.0)
    e = g.avancer(17.0)
    assert e.phase is Phase.PREPARATION and e.index == 1
    g.avancer(20.0)
    g.avancer(23.0)
    e = g.avancer(24.0)
    assert e.phase is Phase.TERMINE


def test_un_grand_saut_d_horloge_ne_perd_aucun_evenement():
    g = guide()
    g.avancer(10.0)
    e = g.avancer(16.5)  # a franchi le début ET la fin de capture
    assert e.debut_capture and e.fin_capture


def test_sans_consigne_le_guide_est_termine():
    g = Guide("bonjour", [], preparation=3.0, duree=3.0, pause=1.0)
    assert g.avancer(0.0).phase is Phase.TERMINE


def test_durees_invalides():
    with pytest.raises(ConfigurationError):
        Guide("bonjour", plan_consignes("bonjour", 0, 1), preparation=3.0, duree=0.0, pause=1.0)
