"""Réglages par variables d'environnement et point d'entrée en ligne de commande."""

import cv2
import numpy as np
import pytest
import zmq

from acquisition.__main__ import main
from acquisition.config import Settings
from acquisition.errors import ConfigError


def test_valeurs_par_defaut():
    s = Settings.from_env({"ACQ_SOURCE": "rtsp://127.0.0.1:8554/cam"})
    assert s.diff_threshold == 5.0 and s.zmq_endpoint.startswith("tcp://")
    assert s.pid_pan.dead_zone > 0


def test_source_obligatoire():
    with pytest.raises(ConfigError, match="ACQ_SOURCE"):
        Settings.from_env({})


def test_seuil_et_gains_lus_dans_l_environnement():
    s = Settings.from_env({"ACQ_SOURCE": "v.mp4", "ACQ_DIFF_THRESHOLD": "12.5", "ACQ_PID_KP": "0.4"})
    assert s.diff_threshold == 12.5 and s.pid_pan.kp == 0.4 and s.pid_tilt.kp == 0.4


def test_nombre_invalide_refuse():
    with pytest.raises(ConfigError, match="ACQ_DIFF_THRESHOLD"):
        Settings.from_env({"ACQ_SOURCE": "v.mp4", "ACQ_DIFF_THRESHOLD": "beaucoup"})


def test_main_traite_un_fichier_et_envoie_au_moteur(tmp_path):
    video = tmp_path / "v.avi"
    ecrivain = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"MJPG"), 10, (64, 48))
    for i in range(10):
        ecrivain.write(np.full((48, 64, 3), i * 25, np.uint8))
    ecrivain.release()
    ctx = zmq.Context.instance()
    pull = ctx.socket(zmq.PULL)
    port = pull.bind_to_random_port("tcp://127.0.0.1")
    pull.setsockopt(zmq.RCVTIMEO, 3000)
    env = {"ACQ_SOURCE": str(video), "ACQ_ZMQ_ENDPOINT": f"tcp://127.0.0.1:{port}",
           "ACQ_DIFF_THRESHOLD": "0"}
    try:
        assert main([], env) == 0
        assert len(pull.recv_multipart()) == 2
    finally:
        pull.close()


def test_identifiants_onvif_repris_de_camera_rtsp_url_si_absents():
    s = Settings.from_env({"ACQ_SOURCE": "x", "ACQ_ONVIF_HOST": "10.42.0.59",
                           "CAMERA_RTSP_URL": "rtsp://admin:p%40ss@10.42.0.59:554/live/ch0"})
    assert (s.onvif_user, s.onvif_password) == ("admin", "p@ss")


def test_identifiants_onvif_explicites_prioritaires():
    s = Settings.from_env({"ACQ_SOURCE": "x", "ACQ_ONVIF_USER": "moi", "ACQ_ONVIF_PASSWORD": "mdp",
                           "CAMERA_RTSP_URL": "rtsp://admin:autre@10.42.0.59:554/x"})
    assert (s.onvif_user, s.onvif_password) == ("moi", "mdp")


def test_le_mot_de_passe_n_apparait_pas_dans_la_representation():
    s = Settings.from_env({"ACQ_SOURCE": "x", "ACQ_ONVIF_USER": "moi", "ACQ_ONVIF_PASSWORD": "secretXYZ"})
    assert "secretXYZ" not in repr(s)


def test_detecteur_pose_par_defaut_et_hog_au_choix():
    assert Settings.from_env({"ACQ_SOURCE": "x"}).detector == "pose"
    assert Settings.from_env({"ACQ_SOURCE": "x", "ACQ_DETECTOR": "hog"}).detector == "hog"


def test_detecteur_inconnu_refuse():
    with pytest.raises(ConfigError, match="ACQ_DETECTOR"):
        Settings.from_env({"ACQ_SOURCE": "x", "ACQ_DETECTOR": "yolo"})


def test_reglages_de_lissage():
    s = Settings.from_env({"ACQ_SOURCE": "x", "ACQ_SMOOTHING_ALPHA": "0.3", "ACQ_HOLD_FRAMES": "20"})
    assert s.smoothing_alpha == 0.3 and s.hold_frames == 20


def test_tilt_desactive_par_defaut_et_activable():
    assert Settings.from_env({"ACQ_SOURCE": "x"}).tilt_enabled is True  # V1 : pan et tilt
    assert Settings.from_env({"ACQ_SOURCE": "x", "ACQ_TILT_ENABLED": "0"}).tilt_enabled is False


def test_impulsions_de_la_boucle_lente_reglables():
    s = Settings.from_env({"ACQ_SOURCE": "x"})
    assert (s.ptz_pulse, s.ptz_settle) == (0.3, 1.3)
    s = Settings.from_env({"ACQ_SOURCE": "x", "ACQ_PTZ_PULSE": "0.2", "ACQ_PTZ_SETTLE": "1.0"})
    assert (s.ptz_pulse, s.ptz_settle) == (0.2, 1.0)


def test_impulsion_invalide_refusee():
    with pytest.raises(ConfigError, match="ACQ_PTZ_PULSE"):
        Settings.from_env({"ACQ_SOURCE": "x", "ACQ_PTZ_PULSE": "0"})


def test_zone_morte_du_tilt_plus_large_que_celle_du_pan_et_reglable():
    s = Settings.from_env({"ACQ_SOURCE": "x"})
    assert s.pid_tilt.dead_zone == 0.3 and s.pid_pan.dead_zone == 0.2
    s = Settings.from_env({"ACQ_SOURCE": "x", "ACQ_TILT_DEAD_ZONE": "0.4"})
    assert s.pid_tilt.dead_zone == 0.4


def test_lecteur_rtsp_ffmpeg_par_defaut_et_opencv_au_choix():
    assert Settings.from_env({"ACQ_SOURCE": "rtsp://x"}).reader == "ffmpeg"
    assert Settings.from_env({"ACQ_SOURCE": "rtsp://x", "ACQ_READER": "opencv"}).reader == "opencv"


def test_lecteur_inconnu_refuse():
    with pytest.raises(ConfigError, match="ACQ_READER"):
        Settings.from_env({"ACQ_SOURCE": "x", "ACQ_READER": "gstreamer"})


def test_impulsions_de_recherche_reglables():
    assert Settings.from_env({"ACQ_SOURCE": "x"}).search_pulses == 3
    assert Settings.from_env({"ACQ_SOURCE": "x", "ACQ_SEARCH_PULSES": "0"}).search_pulses == 0


def test_periode_de_grace_au_demarrage_reglable():
    assert Settings.from_env({"ACQ_SOURCE": "x"}).startup_grace == 3.0
    assert Settings.from_env({"ACQ_SOURCE": "x", "ACQ_STARTUP_GRACE": "0"}).startup_grace == 0.0


def test_periode_de_grace_negative_refusee():
    with pytest.raises(ConfigError, match="ACQ_STARTUP_GRACE"):
        Settings.from_env({"ACQ_SOURCE": "x", "ACQ_STARTUP_GRACE": "-1"})


def test_verrouillage_de_la_cible_desactive_par_defaut():
    assert not Settings.from_env({"ACQ_SOURCE": "x"}).lock_target
    assert Settings.from_env({"ACQ_SOURCE": "x", "ACQ_LOCK_TARGET": "1"}).lock_target


def test_main_continue_sans_pan_tilt_quand_onvif_est_injoignable(tmp_path, monkeypatch, caplog):
    import logging
    from acquisition import onvif_ptz
    from acquisition.errors import PtzError

    def refuse(*_a, **_k):
        raise PtzError("caméra injoignable sur 127.0.0.1:8899")

    monkeypatch.setattr(onvif_ptz, "connecter", refuse)
    video = tmp_path / "v.avi"
    ecrivain = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"MJPG"), 10, (64, 48))
    for i in range(5):
        ecrivain.write(np.full((48, 64, 3), i * 25, np.uint8))
    ecrivain.release()
    ctx = zmq.Context.instance()
    pull = ctx.socket(zmq.PULL)
    port = pull.bind_to_random_port("tcp://127.0.0.1")
    env = {"ACQ_SOURCE": str(video), "ACQ_ZMQ_ENDPOINT": f"tcp://127.0.0.1:{port}",
           "ACQ_DIFF_THRESHOLD": "0", "ACQ_ONVIF_HOST": "127.0.0.1"}
    # un fichier vidéo n'utilise pas ONVIF : on force la voie caméra en déclarant que la source gère le pan/tilt
    from acquisition import sources
    monkeypatch.setattr(sources.FileSource, "supports_ptz", True, raising=False)
    try:
        with caplog.at_level(logging.WARNING):
            assert main([], env) == 0
    finally:
        pull.close(linger=0)
    assert any("pan/tilt" in r.getMessage() and r.levelno == logging.WARNING for r in caplog.records)
