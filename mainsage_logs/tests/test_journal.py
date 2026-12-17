"""Tests du module de logs partagé : format JSON lignes, masquage, rotation, lecture."""
import json
import logging

import pytest

from mainsage_logs import configurer, dossier_logs, masquer
from mainsage_logs.lecture import lire_dernieres, suivre_lignes


@pytest.fixture(autouse=True)
def racine_propre():
    racine = logging.getLogger()
    avant = racine.handlers[:]
    yield
    for h in racine.handlers[:]:
        if h not in avant:
            racine.removeHandler(h)
            h.close()


def _lignes(dossier, source):
    return [json.loads(l) for l in (dossier / f"{source}.jsonl").read_text(encoding="utf-8").splitlines()]


def test_dossier_logs_prend_la_variable_denvironnement(tmp_path):
    assert dossier_logs({"MAINSAGE_LOG_DIR": str(tmp_path)}) == tmp_path


def test_dossier_logs_par_defaut_hors_depot():
    d = dossier_logs({})
    assert d.name == "mainsage-logs"


def test_ecrit_une_ligne_json_avec_horodatage_source_niveau(tmp_path):
    configurer("acq", env={"MAINSAGE_LOG_DIR": str(tmp_path)}, console=False)
    logging.getLogger("acquisition.test").warning("bonjour %s", "monde")
    ligne = _lignes(tmp_path, "acq")[-1]
    assert ligne["source"] == "acq"
    assert ligne["niveau"] == "WARNING"
    assert ligne["logger"] == "acquisition.test"
    assert ligne["msg"] == "bonjour monde"
    assert ligne["t"].endswith("Z") or "+" in ligne["t"]


def test_configurer_est_idempotent(tmp_path):
    env = {"MAINSAGE_LOG_DIR": str(tmp_path)}
    configurer("acq", env=env, console=False)
    configurer("acq", env=env, console=False)
    logging.getLogger("x").warning("une fois")
    assert len(_lignes(tmp_path, "acq")) == 1


def test_masque_identifiants_des_urls_rtsp():
    assert masquer("ouvre rtsp://admin:s3cret@192.168.1.5:554/live") == "ouvre rtsp://***@192.168.1.5:554/live"


def test_masque_mots_de_passe_et_jetons():
    assert "s3cret" not in masquer("password=s3cret")
    assert "abc123" not in masquer('{"token": "abc123"}')
    assert "xyz" not in masquer("Authorization: Bearer xyz")


def test_le_masquage_s_applique_aux_logs_ecrits(tmp_path):
    configurer("acq", env={"MAINSAGE_LOG_DIR": str(tmp_path)}, console=False)
    logging.getLogger("x").error("connexion rtsp://u:p@cam/x échouée")
    assert "u:p" not in (tmp_path / "acq.jsonl").read_text(encoding="utf-8")


def test_les_exceptions_sont_ecrites_masquees(tmp_path):
    configurer("acq", env={"MAINSAGE_LOG_DIR": str(tmp_path)}, console=False)
    try:
        raise ValueError("échec rtsp://u:p@cam/x")
    except ValueError:
        logging.getLogger("x").exception("boum")
    ligne = _lignes(tmp_path, "acq")[-1]
    assert "ValueError" in ligne["exc"]
    assert "u:p" not in ligne["exc"]


def test_dossier_illisible_ne_fait_pas_planter(tmp_path):
    fichier = tmp_path / "pas-un-dossier"
    fichier.write_text("x")
    configurer("acq", env={"MAINSAGE_LOG_DIR": str(fichier / "sous")}, console=False)
    logging.getLogger("x").warning("ok quand même")


def test_rotation_limite_la_taille(tmp_path):
    configurer("acq", env={"MAINSAGE_LOG_DIR": str(tmp_path), "MAINSAGE_LOG_MAX_OCTETS": "2000"}, console=False)
    for i in range(200):
        logging.getLogger("x").warning("ligne numéro %d avec du remplissage", i)
    assert (tmp_path / "acq.jsonl.1").exists()
    assert not (tmp_path / "acq.jsonl.4").exists()


def test_niveau_via_variable(tmp_path):
    configurer("acq", env={"MAINSAGE_LOG_DIR": str(tmp_path), "MAINSAGE_LOG_LEVEL": "ERROR"}, console=False)
    logging.getLogger("x").warning("ignoré")
    logging.getLogger("x").error("gardé")
    assert [l["msg"] for l in _lignes(tmp_path, "acq")] == ["gardé"]


def test_lire_dernieres_fusionne_les_sources_par_date(tmp_path):
    (tmp_path / "a.jsonl").write_text(
        '{"t":"2026-01-01T00:00:01Z","source":"a","niveau":"INFO","logger":"l","msg":"un"}\n'
        '{"t":"2026-01-01T00:00:03Z","source":"a","niveau":"INFO","logger":"l","msg":"trois"}\n')
    (tmp_path / "b.jsonl").write_text('{"t":"2026-01-01T00:00:02Z","source":"b","niveau":"ERROR","logger":"l","msg":"deux"}\n')
    assert [e["msg"] for e in lire_dernieres(tmp_path)] == ["un", "deux", "trois"]
    assert [e["msg"] for e in lire_dernieres(tmp_path, n=2)] == ["deux", "trois"]
    assert [e["msg"] for e in lire_dernieres(tmp_path, source="b")] == ["deux"]
    assert [e["msg"] for e in lire_dernieres(tmp_path, niveau="ERROR")] == ["deux"]


def test_lire_ignore_les_lignes_invalides_et_dossier_absent(tmp_path):
    (tmp_path / "a.jsonl").write_text('pas du json\n{"t":"2026-01-01T00:00:01Z","source":"a","niveau":"INFO","logger":"l","msg":"ok"}\n')
    assert [e["msg"] for e in lire_dernieres(tmp_path)] == ["ok"]
    assert lire_dernieres(tmp_path / "absent") == []


def test_suivre_lignes_voit_les_nouvelles_entrees(tmp_path):
    f = tmp_path / "a.jsonl"
    f.write_text("")
    suivi = suivre_lignes(tmp_path)
    assert list(suivi.nouvelles()) == []
    with f.open("a", encoding="utf-8") as fh:
        fh.write('{"t":"2026-01-01T00:00:01Z","source":"a","niveau":"INFO","logger":"l","msg":"neuf"}\n')
    assert [e["msg"] for e in suivi.nouvelles()] == ["neuf"]
    assert list(suivi.nouvelles()) == []


def test_exception_fatale_est_journalisee(tmp_path, monkeypatch):
    monkeypatch.setattr("sys.excepthook", lambda *a: None)
    configurer("acq", env={"MAINSAGE_LOG_DIR": str(tmp_path)}, console=False)
    import sys
    try:
        raise RuntimeError("fatal rtsp://u:p@cam/x")
    except RuntimeError:
        sys.excepthook(*sys.exc_info())
    ligne = _lignes(tmp_path, "acq")[-1]
    assert ligne["niveau"] == "CRITICAL" and "RuntimeError" in ligne["exc"] and "u:p" not in ligne["exc"]


# --- envoi au collecteur HTTP, avec repli sur le fichier local ---

import http.server
import threading

from mainsage_logs.journal import vider_envois


class _Collecteur(http.server.BaseHTTPRequestHandler):
    recus: list = []

    def do_POST(self):
        corps = self.rfile.read(int(self.headers["Content-Length"])).decode("utf-8")
        type(self).recus += [json.loads(l) for l in corps.splitlines() if l]
        self.send_response(204)
        self.end_headers()

    def log_message(self, *_):
        pass


@pytest.fixture
def collecteur():
    _Collecteur.recus = []
    serveur = http.server.HTTPServer(("127.0.0.1", 0), _Collecteur)
    threading.Thread(target=serveur.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{serveur.server_port}/logs"
    serveur.shutdown()


def test_envoie_au_collecteur_sans_ecrire_le_fichier(tmp_path, collecteur):
    configurer("acq", env={"MAINSAGE_LOG_DIR": str(tmp_path), "MAINSAGE_LOG_URL": collecteur}, console=False)
    logging.getLogger("x").warning("vers le collecteur rtsp://u:p@cam/x")
    vider_envois()
    assert [e["msg"] for e in _Collecteur.recus] == ["vers le collecteur rtsp://***@cam/x"]
    assert _Collecteur.recus[0]["source"] == "acq"
    assert not (tmp_path / "acq.jsonl").exists()


def test_repli_sur_le_fichier_si_collecteur_absent(tmp_path):
    env = {"MAINSAGE_LOG_DIR": str(tmp_path), "MAINSAGE_LOG_URL": "http://127.0.0.1:9/logs"}
    configurer("acq", env=env, console=False)
    logging.getLogger("x").warning("perdu sinon")
    vider_envois()
    assert [l["msg"] for l in _lignes(tmp_path, "acq")] == ["perdu sinon"]
