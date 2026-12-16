"""Garde-fous du compose.yaml : un conteneur par bloc, aucun secret en clair (cahier des charges, § 4)."""
import re
from pathlib import Path

import pytest
import yaml

RACINE = Path(__file__).resolve().parent.parent
COMPOSE = yaml.safe_load((RACINE / "compose.yaml").read_text(encoding="utf-8"))
SERVICES = COMPOSE["services"]


def test_un_conteneur_par_bloc():
    assert set(SERVICES) == {"mediamtx", "acquisition", "moteur", "backend", "frontend", "logs"}


def test_les_dockerfiles_existent():
    for nom in ("acquisition", "moteur", "backend", "logs"):
        chemin = SERVICES[nom]["build"]["dockerfile"]
        assert (RACINE / chemin).is_file(), chemin


def test_la_base_est_dans_un_volume_nomme():
    assert "donnees-backend" in COMPOSE["volumes"]
    assert any(v.startswith("donnees-backend:") for v in SERVICES["backend"]["volumes"])


def test_les_secrets_viennent_de_l_environnement():
    texte = (RACINE / "compose.yaml").read_text(encoding="utf-8")
    assert not re.search(r"rtsp://[^$\s]+:[^$\s@]+@", texte), "URL RTSP avec mot de passe en clair"
    assert "${CAMERA_RTSP_URL" in texte


def test_le_zeromq_reste_dans_le_reseau_du_compose():
    publies = [str(p) for p in SERVICES["moteur"].get("ports", [])]
    assert not any("5555" in p for p in publies), "le flux d'images ne doit pas sortir du réseau Docker"


def test_seuls_les_ports_utiles_au_navigateur_sont_publies():
    assert "9997" not in str(SERVICES["mediamtx"].get("ports", [])), "l'API MediaMTX reste interne"


def test_les_services_redemarrent_et_attendent_leurs_dependances():
    assert SERVICES["acquisition"]["depends_on"].keys() >= {"mediamtx", "moteur"}
    assert "backend" in SERVICES["moteur"]["depends_on"]
    for s in SERVICES.values():
        assert s["restart"] == "unless-stopped"


def test_env_example_couvre_les_variables_du_compose():
    texte = (RACINE / "compose.yaml").read_text(encoding="utf-8")
    exemple = (RACINE / ".env.example").read_text(encoding="utf-8")
    for nom in set(re.findall(r"\$\{([A-Z_]+)(?::?[-?][^}]*)?\}", texte)):
        assert re.search(rf"^#?\s*{nom}=", exemple, re.M), f"{nom} absent de .env.example"


def test_les_blocs_envoient_leurs_logs_au_conteneur_logs():
    for nom in ("acquisition", "moteur", "backend"):
        assert SERVICES[nom]["environment"]["MAINSAGE_LOG_URL"] == "http://logs:9880/logs", nom


def test_le_collecteur_n_est_publie_qu_en_local():
    assert all(str(p).startswith("127.0.0.1:") for p in SERVICES["logs"]["ports"])


def test_images_amd64_pour_linux_et_windows():
    for nom, s in SERVICES.items():
        assert s["platform"] == "linux/amd64", nom
        assert s.get("network_mode") != "host", f"{nom} : network_mode host n'existe pas sous Docker Desktop"


def test_la_surcharge_reseau_hote_ne_concerne_que_mediamtx():
    class Chargeur(yaml.SafeLoader):
        """Ignore la balise !reset propre à Compose."""

    Chargeur.add_constructor("!reset", lambda c, n: [])
    surcharge = yaml.load((RACINE / "compose.hote.yaml").read_text(encoding="utf-8"), Chargeur)["services"]
    assert surcharge["mediamtx"]["network_mode"] == "host"
    assert [n for n, s in surcharge.items() if s.get("network_mode") == "host"] == ["mediamtx"]
    for nom in ("acquisition", "backend"):
        assert "mediamtx:host-gateway" in surcharge[nom]["extra_hosts"], nom
    assert not re.search(r"rtsp://[^$\s]+:[^$\s@]+@", (RACINE / "compose.hote.yaml").read_text(encoding="utf-8"))
