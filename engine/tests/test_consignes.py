"""Consignes de variation : ce que le signeur doit faire à chaque exemple."""
import pytest

from lsf_engine.enregistrement.consignes import CONSIGNES, plan_consignes
from lsf_engine.errors import ConfigurationError


def test_la_premiere_consigne_est_lente_et_correcte():
    assert CONSIGNES[0].code == "lent"
    assert "lentement" in CONSIGNES[0].texte


def test_codes_uniques():
    codes = [c.code for c in CONSIGNES]
    assert len(set(codes)) == len(codes)


def test_le_plan_contient_le_nombre_demande():
    assert len(plan_consignes("bonjour", deja=0, cible=24)) == 24


def test_le_plan_cite_le_signe():
    assert all("bonjour" in c.texte for c in plan_consignes("bonjour", deja=0, cible=5))


def test_le_plan_cycle_sur_toutes_les_consignes():
    plan = plan_consignes("bonjour", deja=0, cible=2 * len(CONSIGNES))
    assert [c.code for c in plan[: len(CONSIGNES)]] == [c.code for c in CONSIGNES]
    assert [c.code for c in plan[len(CONSIGNES):]] == [c.code for c in CONSIGNES]


def test_reprise_continue_la_ou_on_s_est_arrete():
    plan = plan_consignes("bonjour", deja=3, cible=len(CONSIGNES))
    assert plan[0].code == CONSIGNES[3].code


def test_rien_a_faire_quand_la_cible_est_atteinte():
    assert plan_consignes("bonjour", deja=24, cible=24) == []


def test_cible_negative_refusee():
    with pytest.raises(ConfigurationError):
        plan_consignes("bonjour", deja=0, cible=-1)
