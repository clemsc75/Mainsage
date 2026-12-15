"""Collecteur HTTP : reçoit des lignes JSON et les range par source."""
import json
import threading
import urllib.error
import urllib.request

import pytest

from mainsage_logs.collecteur import creer_serveur
from mainsage_logs.lecture import lire_dernieres


@pytest.fixture
def serveur(tmp_path):
    s = creer_serveur(tmp_path, port=0, adresse="127.0.0.1")
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield s, f"http://127.0.0.1:{s.server_port}"
    s.shutdown()
    s.server_close()


def _poster(url, corps: bytes):
    return urllib.request.urlopen(urllib.request.Request(url + "/logs", data=corps, method="POST"), timeout=2)


def ligne(source="acq", msg="ok", **extra):
    return json.dumps({"t": "2026-01-01T00:00:01.000Z", "source": source, "niveau": "INFO", "logger": "l", "msg": msg, **extra})


def test_range_les_lignes_par_source(serveur, tmp_path):
    _, url = serveur
    assert _poster(url, f"{ligne('acq')}\n{ligne('moteur', 'deux')}\n".encode()).status == 204
    assert [e["msg"] for e in lire_dernieres(tmp_path, source="moteur")] == ["deux"]
    assert (tmp_path / "acq.jsonl").exists()


def test_masque_les_secrets_recus(serveur, tmp_path):
    _, url = serveur
    _poster(url, ligne(msg="rtsp://u:p@cam/x password=abc").encode())
    texte = (tmp_path / "acq.jsonl").read_text()
    assert "u:p" not in texte and "abc" not in texte


def test_refuse_un_nom_de_source_dangereux(serveur, tmp_path):
    _, url = serveur
    _poster(url, ligne(source="../../etc/passwd").encode())
    assert not list(tmp_path.rglob("passwd*"))
    assert [e["source"] for e in lire_dernieres(tmp_path)] == ["inconnue"]


def test_ignore_les_lignes_invalides(serveur, tmp_path):
    _, url = serveur
    _poster(url, f"pas du json\n{ligne()}\n".encode())
    assert len(lire_dernieres(tmp_path)) == 1


def test_refuse_un_corps_trop_gros(serveur):
    _, url = serveur
    # Le serveur répond 413 sans lire le corps : selon la course entre l'envoi et la
    # fermeture, le client voit la réponse 413 ou une coupure de connexion.
    with pytest.raises((urllib.error.HTTPError, ConnectionError, urllib.error.URLError)) as e:
        _poster(url, b"x" * (2 * 1024 * 1024))
    if isinstance(e.value, urllib.error.HTTPError):
        assert e.value.code == 413


def test_sante(serveur):
    _, url = serveur
    assert urllib.request.urlopen(url + "/health", timeout=2).status == 200
