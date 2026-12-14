"""Choix d'un signe, du signeur, et recherche dans la base parlr."""
import json

from lsf_engine.enregistrement.reference import rechercher_signes
from lsf_engine.enregistrement.selection import choisir_signe, choisir_signeur


def base(tmp_path, cles):
    (tmp_path / "vocabulaire.json").write_text(
        json.dumps([{"key": c, "video": f"x/{c}.webm"} for c in cles]), encoding="utf-8")
    return tmp_path


def saisies(*reponses):
    file = list(reponses)
    return lambda invite="": file.pop(0)


def test_recherche_sans_accent_ni_casse_prefixes_d_abord(tmp_path):
    b = base(tmp_path, ["abonnement", "bonjour", "bonjour (1)", "Ça va", "cafe", "bon"])
    assert rechercher_signes(b, "bon")[:2] == ["bon", "bonjour"]
    assert "abonnement" in rechercher_signes(b, "bon")
    assert rechercher_signes(b, "ca")[0] in ("Ça va", "cafe")
    assert "Ça va" in rechercher_signes(b, "ca va")


def test_recherche_limitee_et_sans_resultat(tmp_path):
    b = base(tmp_path, [f"mot{i}" for i in range(30)])
    assert len(rechercher_signes(b, "mot", limite=10)) == 10
    assert rechercher_signes(b, "zzz") == []
    assert rechercher_signes(tmp_path / "absent", "mot") == []


def test_choisir_signe_prend_celui_de_la_base(tmp_path):
    b = base(tmp_path, ["bonjour", "bonjour (1)", "bonheur"])
    sortie = []
    assert choisir_signe("bonj", b, saisies("2"), sortie.append) == "bonjour (1)"


def test_choisir_signe_laisse_la_saisie_libre(tmp_path):
    b = base(tmp_path, ["bonjour"])
    assert choisir_signe("bonj", b, saisies(""), lambda *_: None) == "bonj"
    assert choisir_signe("zzz", b, saisies(), lambda *_: None) == "zzz"  # aucune proposition : pas de question
    assert choisir_signe("bonj", None, saisies(), lambda *_: None) == "bonj"  # pas de base


def test_choisir_signeur_existant_ou_nouveau():
    existants = {"s01": 12, "s03": 4}
    assert choisir_signeur(existants, "s04", saisies("2"), lambda *_: None) == "s03"
    assert choisir_signeur(existants, "s04", saisies("n"), lambda *_: None) == "s04"
    assert choisir_signeur({}, "s01", saisies(), lambda *_: None) == "s01"  # personne encore : pas de question


def test_choisir_signeur_redemande_apres_une_reponse_invalide():
    assert choisir_signeur({"s01": 1}, "s02", saisies("7", "x", "1"), lambda *_: None) == "s01"
