"""Ajouts à la session et au vocabulaire pour l'enregistrement guidé."""
import json

import pytest

from lsf_engine.enregistrement.session import SessionEnregistrement
from lsf_engine.errors import ConfigurationError
from lsf_engine.vocabulaire import Vocabulaire


def session(tmp_path, vocab=None, signeur="s01"):
    return SessionEnregistrement(tmp_path, vocab or Vocabulaire(("bonjour", "merci")), signeur, True)


def enregistrer(s, signe, consigne=None):
    p = s.prochain_chemin(signe)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.touch()
    s.enregistrer_meta(signe, p, nb_images=45, fps=15.0, consigne=consigne)


def test_la_consigne_est_stockee_dans_les_metadonnees(tmp_path):
    s = session(tmp_path)
    enregistrer(s, "bonjour", consigne="rapide")
    ligne = json.loads((tmp_path / "meta.jsonl").read_text(encoding="utf-8"))
    assert ligne["consigne"] == "rapide"


def test_sans_consigne_le_champ_est_absent(tmp_path):
    s = session(tmp_path)
    enregistrer(s, "bonjour")
    assert "consigne" not in json.loads((tmp_path / "meta.jsonl").read_text(encoding="utf-8"))


def test_compteur_par_signe_pour_reprendre_un_mot(tmp_path):
    s = session(tmp_path)
    assert s.nombre_exemples("bonjour") == 0
    enregistrer(s, "bonjour")
    enregistrer(s, "bonjour")
    enregistrer(s, "merci")
    assert s.nombre_exemples("bonjour") == 2
    assert s.compteurs() == {"bonjour": 2, "merci": 1}


def test_le_compteur_compte_tous_les_signeurs(tmp_path):
    enregistrer(session(tmp_path, signeur="s01"), "bonjour")
    enregistrer(session(tmp_path, signeur="s02"), "bonjour")
    assert session(tmp_path, signeur="s03").nombre_exemples("bonjour") == 2
    assert session(tmp_path, signeur="s02").nombre_exemples_signeur("bonjour") == 1


def test_vocabulaire_ajoute_un_mot():
    v = Vocabulaire(("bonjour",)).avec("Merci ")
    assert v.signes == ("bonjour", "merci")


def test_vocabulaire_refuse_un_doublon_ou_un_mot_vide():
    with pytest.raises(ConfigurationError):
        Vocabulaire(("bonjour",)).avec("bonjour")
    with pytest.raises(ConfigurationError):
        Vocabulaire(("bonjour",)).avec("  ")


def test_vocabulaire_s_ecrit_et_se_relit(tmp_path):
    f = tmp_path / "v.json"
    Vocabulaire(("bonjour", "ça va")).ecrire(f)
    assert Vocabulaire.depuis_fichier(f).signes == ("bonjour", "ça va")
