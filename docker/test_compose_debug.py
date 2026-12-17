"""Garde-fous de compose.debug.yaml : page de débogage V1 locale, sans secret en clair."""
import re
from pathlib import Path

import yaml

RACINE = Path(__file__).resolve().parent.parent
TEXTE = (RACINE / "compose.debug.yaml").read_text(encoding="utf-8")
SERVICES = yaml.safe_load(TEXTE)["services"]


def test_la_page_de_debogage_est_publiee_en_local_sur_8090():
    assert "127.0.0.1:8090:8090" in SERVICES["debug"]["ports"]


def test_le_moteur_publie_le_flux_de_debogage_en_zeromq():
    assert "--debug=tcp://0.0.0.0:5556" in SERVICES["moteur"]["command"]


def test_les_fichiers_de_la_page_existent():
    for nom in ("Dockerfile", "index.html", "pont.py"):
        assert (RACINE / "debug" / nom).is_file(), nom


def test_aucun_secret_en_clair():
    assert not re.search(r"rtsp://[^$\s]+:[^$\s@]+@", TEXTE)
