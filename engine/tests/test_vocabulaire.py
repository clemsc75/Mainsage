"""Le vocabulaire vient d'un fichier de configuration, jamais du code (liste non figée)."""
import json

import pytest

from lsf_engine.errors import ConfigurationError
from lsf_engine.vocabulaire import Vocabulaire


def ecrire(chemin, contenu):
    chemin.write_text(json.dumps(contenu), encoding="utf-8")
    return chemin


def test_charge_la_liste_des_signes(tmp_path):
    f = ecrire(tmp_path / "v.json", {"version": "t", "signes": ["bonjour", "merci"]})
    v = Vocabulaire.depuis_fichier(f)
    assert v.signes == ("bonjour", "merci")
    assert v.index("merci") == 1
    assert v.etiquette(0) == "bonjour"
    assert len(v) == 2


def test_refuse_les_doublons(tmp_path):
    f = ecrire(tmp_path / "v.json", {"signes": ["a", "a"]})
    with pytest.raises(ConfigurationError):
        Vocabulaire.depuis_fichier(f)


def test_refuse_un_vocabulaire_vide(tmp_path):
    f = ecrire(tmp_path / "v.json", {"signes": []})
    with pytest.raises(ConfigurationError):
        Vocabulaire.depuis_fichier(f)


def test_fichier_absent_ou_invalide(tmp_path):
    with pytest.raises(ConfigurationError):
        Vocabulaire.depuis_fichier(tmp_path / "absent.json")
    (tmp_path / "x.json").write_text("{pas du json", encoding="utf-8")
    with pytest.raises(ConfigurationError):
        Vocabulaire.depuis_fichier(tmp_path / "x.json")


def test_signe_inconnu(tmp_path):
    v = Vocabulaire(("a",))
    with pytest.raises(ConfigurationError):
        v.index("z")
