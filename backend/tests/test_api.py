"""Tests du contrat d'API (REST + WebSocket). Chaque test cite l'exigence visée."""
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.config import Config
from app.main import create_app
from tests.conftest import MSG, T0


def post(client, **over):
    return client.post("/api/recognitions", json={**MSG, **over})


def test_status_donne_etat_et_video(client):  # WEB-04
    r = client.get("/api/status").json()
    assert r["camera_connected"] and r["video_url"] and r["whep_url"]
    assert r["source"] == {"kind": "camera", "name": "Wansview Q5"}
    assert set(r) == {"source", "camera_connected", "engine_active", "latency_ms", "fps_after_selection",
                      "video_url", "whep_url"}


def test_camera_deconnectee(client, camera):  # WEB-04
    camera["up"] = False
    assert client.get("/api/status").json()["camera_connected"] is False


def test_moteur_inactif_puis_actif_apres_signe_de_vie(client, clock):  # WEB-04
    assert client.get("/api/status").json()["engine_active"] is False
    client.post("/api/engine/heartbeat", json={"fps_after_selection": 8.4})
    s = client.get("/api/status").json()
    assert s["engine_active"] is True and s["fps_after_selection"] == 8.4
    clock.advance(31)
    assert client.get("/api/status").json()["engine_active"] is False


def test_une_traduction_vaut_signe_de_vie(client):  # WEB-04
    post(client, frame_timestamp=T0.isoformat())
    assert client.get("/api/status").json()["engine_active"] is True


def test_latence_mesuree_depuis_l_image_d_origine(client, clock):  # WEB-04, NFR latence
    clock.advance(1.2)
    post(client, frame_timestamp=T0.isoformat())
    assert client.get("/api/status").json()["latency_ms"] == 1200


def test_reglages_par_defaut_et_modifiables(client):  # BCK-04
    s = client.get("/api/settings").json()
    assert s["mode"] == "word" and s["pid"]["kp"] == 0.6
    s["mode"], s["diff_threshold_pct"] = "phrase", 5
    assert client.put("/api/settings", json=s).json()["mode"] == "phrase"
    assert client.get("/api/settings").json()["diff_threshold_pct"] == 5


def test_reglage_invalide_refuse(client):  # BCK-04
    s = client.get("/api/settings").json()
    s["confidence_threshold"] = 3
    assert client.put("/api/settings", json=s).status_code == 422


def test_reglages_conserves_apres_redemarrage(config):  # BCK-02, BCK-04
    with TestClient(create_app(config)) as c:
        s = c.get("/api/settings").json()
        s["pid"]["kp"] = 1.5
        c.put("/api/settings", json=s)
    with TestClient(create_app(config)) as c:
        assert c.get("/api/settings").json()["pid"]["kp"] == 1.5


def test_message_moteur_stocke_et_historique(client):  # BCK-01, BCK-02
    r = post(client)
    assert r.status_code == 201 and r.json()["id"] == 1
    assert [s["id"] for s in client.get("/api/sessions").json()] == ["2026-11-24-a"]
    hist = client.get("/api/sessions/2026-11-24-a/recognitions").json()
    assert hist[0]["top"]["label"] == "bonjour" and len(hist[0]["alternatives"]) == 2
    assert hist[0]["alternatives"][0] == {"label": "merci", "p": 0.18}  # l'ordre est conservé
    assert client.get("/api/sessions/current").json()["id"] == "2026-11-24-a"


def test_historique_conserve_apres_redemarrage(config):  # BCK-02
    with TestClient(create_app(config)) as c:
        post(c)
    with TestClient(create_app(config)) as c:
        assert len(c.get("/api/sessions/2026-11-24-a/recognitions").json()) == 1
        assert post(c).json()["id"] == 2


def test_historique_dans_l_ordre_d_arrivee(client):  # BCK-02
    for label in ("a", "b", "c"):
        post(client, top={"label": label, "p": 0.9})
    labels = [t["top"]["label"] for t in client.get("/api/sessions/2026-11-24-a/recognitions").json()]
    assert labels == ["a", "b", "c"]


def test_message_moteur_invalide(client):  # BCK-01
    assert post(client, top={"label": "x", "p": 2}).status_code == 422
    assert client.post("/api/recognitions", json={"session_id": "x"}).status_code == 422
    assert client.get("/api/sessions").json() == []  # rien n'est stocké


def test_horodatage_image_repli_sur_l_horodatage_du_message(client):  # WEB-02
    assert post(client).json()["frame_timestamp"] == post(client).json()["timestamp"]


def test_horodatage_image_conserve_quand_fourni(client):  # WEB-02
    fts = (T0 - timedelta(seconds=1)).isoformat()
    r = post(client, frame_timestamp=fts).json()
    assert r["frame_timestamp"].startswith("2026-11-24T21:30:11.415")
    hist = client.get("/api/sessions/2026-11-24-a/recognitions").json()
    assert hist[0]["frame_timestamp"].startswith("2026-11-24T21:30:11.415")


def test_horodatage_sans_fuseau_lu_en_utc(client):  # BCK-01
    r = post(client, timestamp="2026-11-24T21:30:12.415").json()
    assert r["timestamp"].startswith("2026-11-24T21:30:12.415") and r["timestamp"].endswith("Z")


def test_signe_non_reconnu_renvoye_par_le_moteur(client):  # MOT-04
    r = post(client, top={"label": "signe non reconnu", "p": 0.22}).json()
    assert r["recognized"] is False and r["top"]["label"] == "signe non reconnu"


def test_seuil_de_confiance_applique_immediatement(client):  # BCK-04, MOT-04
    s = client.get("/api/settings").json()
    s["confidence_threshold"] = 0.8
    client.put("/api/settings", json=s)
    r = post(client).json()  # bonjour à 0.71 < 0.8
    assert r["recognized"] is False
    assert r["top"] == {"label": "signe non reconnu", "p": 0.71}
    assert r["alternatives"][0] == {"label": "bonjour", "p": 0.71}  # le candidat reste visible


def test_mode_enregistre_avec_la_traduction(client):  # BCK-04
    s = client.get("/api/settings").json()
    s["mode"] = "phrase"
    client.put("/api/settings", json=s)
    assert post(client).json()["mode"] == "phrase"
    assert client.get("/api/sessions/current").json()["mode"] == "phrase"


def test_nouvelle_session_clot_la_precedente(client, clock):  # BCK-01, BCK-02
    post(client, session_id="a")
    clock.advance(60)
    post(client, session_id="b")
    sessions = {s["id"]: s for s in client.get("/api/sessions").json()}
    assert sessions["a"]["ended_at"] is not None and sessions["b"]["ended_at"] is None
    assert client.get("/api/sessions/current").json()["id"] == "b"


def test_session_inconnue(client):  # BCK-02
    assert client.get("/api/sessions/nope/recognitions").status_code == 404
    assert client.get("/api/sessions/current").status_code == 404


def test_websocket_pousse_la_traduction_avec_horodatage_image(client):  # BCK-03, WEB-02
    with client.websocket_connect("/ws") as ws:
        first = ws.receive_json()
        assert first["type"] == "status" and "whep_url" in first["data"]
        post(client, frame_timestamp=T0.isoformat())
        msg = ws.receive_json()
    assert msg["type"] == "translation"
    assert msg["data"]["frame_timestamp"].startswith("2026-11-24T21:30:12")
    assert msg["data"]["top"]["label"] == "bonjour" and msg["data"]["id"] == 1


def test_websocket_plusieurs_clients(client):  # BCK-03
    with client.websocket_connect("/ws") as a, client.websocket_connect("/ws") as b:
        a.receive_json(), b.receive_json()
        post(client)
        assert a.receive_json()["type"] == b.receive_json()["type"] == "translation"


def test_websocket_etat_du_geste(client):  # WEB-02 (point « je signe / j'attends »)
    with client.websocket_connect("/ws") as ws:
        ws.receive_json()
        assert client.post("/api/engine/gesture", json={"state": "signing",
                                                        "frame_timestamp": T0.isoformat()}).status_code == 204
        msg = ws.receive_json()
    assert msg["type"] == "gesture_state" and msg["data"]["state"] == "signing"
    assert msg["data"]["frame_timestamp"].startswith("2026-11-24T21:30:12")


def test_etat_du_geste_invalide(client):
    assert client.post("/api/engine/gesture", json={"state": "danse"}).status_code == 422


def test_websocket_deconnecte_ne_bloque_pas_la_diffusion(client):  # BCK-03
    with client.websocket_connect("/ws") as ws:
        ws.receive_json()
    assert post(client).status_code == 201


def test_choix_de_la_source(client):  # WEB-04
    assert client.put("/api/source", json={"kind": "camera", "name": "Wansview Q5"}).status_code == 200
    r = client.post("/api/source/file", files={"file": ("essai.mp4", b"x", "video/mp4")})
    assert r.json() == {"kind": "file", "name": "essai.mp4"}
    assert client.get("/api/status").json()["source"]["kind"] == "file"
    assert client.get("/api/source").json()["name"] == "essai.mp4"


def test_changement_de_source_diffuse_l_etat(client):  # WEB-04
    with client.websocket_connect("/ws") as ws:
        ws.receive_json()
        client.put("/api/source", json={"kind": "file", "name": "x.mp4"})
        msg = ws.receive_json()
    assert msg["type"] == "status" and msg["data"]["source"]["kind"] == "file"


def test_fichier_enregistre_sous_un_nom_sur(client, config):  # sécurité : pas de traversée de chemin
    client.post("/api/source/file", files={"file": ("../../evil.mp4", b"abc", "video/mp4")})
    saved = list(config.upload_dir.iterdir())
    assert len(saved) == 1 and saved[0].read_bytes() == b"abc"
    assert saved[0].parent == config.upload_dir and ".." not in saved[0].name
    assert client.get("/api/source").json()["name"] == "evil.mp4"


def test_fichier_extension_refusee(client, config):  # sécurité
    r = client.post("/api/source/file", files={"file": ("virus.exe", b"x", "application/octet-stream")})
    assert r.status_code == 415
    assert client.get("/api/source").json()["kind"] == "camera"


def test_fichier_trop_gros_refuse_et_non_conserve(client, config):  # sécurité
    r = client.post("/api/source/file", files={"file": ("gros.mp4", b"0" * (1024 * 1024 + 1), "video/mp4")})
    assert r.status_code == 413
    assert not config.upload_dir.exists() or list(config.upload_dir.iterdir()) == []


def test_source_invalide(client):
    assert client.put("/api/source", json={"kind": "tv", "name": "x"}).status_code == 422


def test_cors_ouvert_en_v1(client):  # WEB (page servie depuis un autre port)
    r = client.get("/api/status", headers={"Origin": "http://localhost:5500"})
    assert r.headers["access-control-allow-origin"] == "*"


def test_openapi_documente_les_routes(client):  # NFR documentation
    paths = client.get("/openapi.json").json()["paths"]
    for p in ("/api/status", "/api/settings", "/api/source", "/api/source/file", "/api/sessions",
              "/api/sessions/current", "/api/sessions/{session_id}/recognitions", "/api/recognitions"):
        assert p in paths


def test_la_base_ne_contient_pas_d_image(config):  # RGPD : seuls les mots et horodatages sont stockés
    import sqlite3
    with TestClient(create_app(config)) as c:
        post(c)
    cols = {r[1] for t in ("sessions", "recognitions", "alternatives")
            for r in sqlite3.connect(config.db_url.removeprefix("sqlite:///")).execute(f"PRAGMA table_info({t})")}
    assert not {c for c in cols if "image" in c or "jpeg" in c or "video" in c}
