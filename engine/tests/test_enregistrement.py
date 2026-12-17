"""MOT-05 : outil d'enregistrement d'exemples (consentement, nommage, métadonnées, capture)."""
import json

import numpy as np
import pytest

from lsf_engine.enregistrement.capture import SourceVideo, enregistrer_exemple
from lsf_engine.enregistrement.session import SessionEnregistrement
from lsf_engine.errors import ConsentementError, EnregistrementError
from lsf_engine.vocabulaire import Vocabulaire

VOCAB = Vocabulaire(("bonjour", "ça va"))


def session(tmp_path, consentement=True, signeur="s01"):
    return SessionEnregistrement(
        racine=tmp_path, vocabulaire=VOCAB, signeur_id=signeur, consentement_ecrit=consentement
    )


def test_refuse_sans_consentement_ecrit(tmp_path):
    with pytest.raises(ConsentementError):
        session(tmp_path, consentement=False)


def test_refuse_un_identifiant_de_signeur_non_anonyme(tmp_path):
    with pytest.raises(ConsentementError):
        session(tmp_path, signeur="Jean Dupont")


def test_chemin_numerote_par_signe_et_signeur(tmp_path):
    s = session(tmp_path)
    p1 = s.prochain_chemin("bonjour")
    assert p1 == tmp_path / "videos" / "bonjour" / "s01_001.mp4"
    s.enregistrer_meta("bonjour", p1, nb_images=30, fps=30.0)
    p1.parent.mkdir(parents=True)
    p1.touch()
    assert s.prochain_chemin("bonjour").name == "s01_002.mp4"


def test_nom_de_dossier_sans_caractere_dangereux(tmp_path):
    s = session(tmp_path)
    assert s.prochain_chemin("ça va").parent.name == "ca-va"


def test_signe_hors_vocabulaire(tmp_path):
    from lsf_engine.errors import ConfigurationError

    with pytest.raises(ConfigurationError):
        session(tmp_path).prochain_chemin("inconnu")


def test_meta_ecrite_en_jsonl_sans_identite(tmp_path):
    s = session(tmp_path)
    chemin = s.prochain_chemin("bonjour")
    s.enregistrer_meta("bonjour", chemin, nb_images=42, fps=30.0)
    ligne = json.loads((tmp_path / "meta.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert ligne["signe"] == "bonjour"
    assert ligne["signeur"] == "s01"
    assert ligne["consentement_ecrit"] is True
    assert ligne["nb_images"] == 42
    assert ligne["fichier"] == "videos/bonjour/s01_001.mp4"


class SourceFausse:
    """Source de test : n images noires, puis fin de flux."""

    def __init__(self, n):
        self.restant = n
        self.fermee = False

    def lire(self):
        if self.restant == 0:
            return None
        self.restant -= 1
        return np.zeros((48, 64, 3), dtype=np.uint8)

    def fermer(self):
        self.fermee = True


class EcrivainFaux:
    def __init__(self):
        self.images = []
        self.ferme = False

    def ecrire(self, image):
        self.images.append(image)

    def fermer(self):
        self.ferme = True


def test_capture_borne_par_le_nombre_d_images():
    source, ecr = SourceFausse(100), EcrivainFaux()
    n = enregistrer_exemple(source, ecr, nb_images_max=30)
    assert n == 30
    assert len(ecr.images) == 30
    assert ecr.ferme


def test_capture_s_arrete_en_fin_de_flux():
    source, ecr = SourceFausse(10), EcrivainFaux()
    assert enregistrer_exemple(source, ecr, nb_images_max=30) == 10


def test_capture_sans_image_est_une_erreur():
    with pytest.raises(EnregistrementError):
        enregistrer_exemple(SourceFausse(0), EcrivainFaux(), nb_images_max=30)


def test_source_video_est_un_protocole():
    assert hasattr(SourceVideo, "lire")
