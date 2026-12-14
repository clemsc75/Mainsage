"""Client terminal : vérifie le backend sans le front (affichage de ce qui est signé)."""
import asyncio
import json
from datetime import datetime, timezone

import pytest
import websockets

from client_terminal import __main__ as cli
from client_terminal.formatting import format_event, format_status
from client_terminal.listener import listen

NOW = datetime(2026, 11, 24, 21, 30, 13, 615000, tzinfo=timezone.utc)
TR = {"type": "translation", "data": {
    "id": 1, "session_id": "s", "timestamp": "2026-11-24T21:30:12.415Z",
    "frame_timestamp": "2026-11-24T21:30:12.415Z", "start_frame": 1, "end_frame": 2,
    "top": {"label": "bonjour", "p": 0.71},
    "alternatives": [{"label": "merci", "p": 0.18}, {"label": "au revoir", "p": 0.06}],
    "recognized": True, "mode": "word", "model_version": "0.3.0"}}


def fmt(msg, **kw):
    return format_event(msg, now=NOW, tz=timezone.utc, color=False, **kw)


def test_traduction_affichee_avec_alternatives_et_latence():  # BCK-03
    line = fmt(TR)
    assert "bonjour" in line and "71 %" in line
    assert "merci 18 %" in line and "au revoir 6 %" in line
    assert "21:30:12" in line and "1.2 s" in line


def test_traduction_sans_horloge_n_affiche_pas_de_latence():
    assert "latence" not in format_event(TR, tz=timezone.utc, color=False)


def test_signe_non_reconnu_marque():  # MOT-04
    msg = {"type": "translation", "data": {**TR["data"], "recognized": False,
                                           "top": {"label": "signe non reconnu", "p": 0.22}}}
    line = fmt(msg)
    assert "signe non reconnu" in line and "?" in line


def test_etat_du_geste():
    msg = {"type": "gesture_state", "data": {"state": "signing", "frame_timestamp": "2026-11-24T21:30:12Z"}}
    assert "je signe" in fmt(msg)
    msg["data"]["state"] = "waiting"
    assert "j'attends" in fmt(msg)


def test_correction_et_phrase_finale():
    corr = {"type": "correction", "data": {"session_id": "s", "translation_id": 2, "old_label": "je",
                                           "new_label": "j'ai", "sentence": "j'ai manger",
                                           "timestamp": "2026-11-24T21:30:12Z"}}
    assert "je" in fmt(corr) and "j'ai" in fmt(corr) and "j'ai manger" in fmt(corr)
    fin = {"type": "sentence_final", "data": {"session_id": "s", "sentence": "j'ai mangé",
                                              "frame_timestamp": "2026-11-24T21:30:12Z"}}
    assert "j'ai mangé" in fmt(fin)


def test_statut():
    st = {"source": {"kind": "camera", "name": "Wansview Q5"}, "camera_connected": True, "engine_active": False,
          "latency_ms": 900, "fps_after_selection": 8.4, "video_url": "http://x/cam", "whep_url": "http://x/cam/whep"}
    out = format_status(st, color=False)
    assert "Wansview Q5" in out and "caméra connectée" in out and "moteur inactif" in out
    assert "900 ms" in out and "8.4" in out


def test_message_inconnu_ignore():
    assert fmt({"type": "autre", "data": {}}) is None


def test_couleurs_seulement_si_demandees():
    assert "\x1b[" not in format_event(TR, tz=timezone.utc, color=False)
    assert "\x1b[" in format_event(TR, tz=timezone.utc, color=True)


class FakeSocket:
    def __init__(self, messages, error=None):
        self.messages, self.error = list(messages), error

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    def __aiter__(self):
        return self._gen()

    async def _gen(self):
        for m in self.messages:
            yield m
        if self.error:
            raise self.error


def test_ecoute_affiche_les_messages_et_se_reconnecte():
    sockets = [FakeSocket([json.dumps(TR)], websockets.ConnectionClosedError(None, None)),
               FakeSocket([json.dumps({"type": "gesture_state",
                                       "data": {"state": "waiting", "frame_timestamp": "2026-11-24T21:30:12Z"}})])]
    printed, pauses = [], []

    async def sleep(s):
        pauses.append(s)

    def connect(url):
        if not sockets:
            raise asyncio.CancelledError
        return sockets.pop(0)

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(listen("ws://x/ws", printed.append, connect=connect, sleep=sleep,
                           render=lambda m: m["type"]))
    assert [p for p in printed if not p.startswith(("connect", "connexion"))] == ["translation", "gesture_state"]
    assert any("connexion perdue" in p for p in printed) and pauses  # une pause avant de se reconnecter


def test_ecoute_ignore_le_json_invalide():
    printed = []
    sockets = [FakeSocket(["pas du json", json.dumps(TR)])]

    def connect(url):
        if not sockets:
            raise asyncio.CancelledError
        return sockets.pop(0)

    async def sleep(s):
        pass

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(listen("ws://x/ws", printed.append, connect=connect, sleep=sleep, render=lambda m: "ok"))
    assert printed == ["connecté à ws://x/ws", "ok"]


def test_url_websocket_derivee_de_l_url_http():
    assert cli.ws_url("http://localhost:8000") == "ws://localhost:8000/ws"
    assert cli.ws_url("https://h:8443/") == "wss://h:8443/ws"


def test_ouvre_le_navigateur_sur_la_video_sauf_option():
    opened = []
    assert cli.open_video("http://localhost:8889/cam", opener=opened.append) is True
    assert opened == ["http://localhost:8889/cam"]
    assert cli.open_video("http://localhost:8889/cam", opener=opened.append, enabled=False) is False
    assert len(opened) == 1


def test_refuse_d_ouvrir_une_adresse_non_http():  # sécurité : jamais file:// ou javascript:
    opened = []
    assert cli.open_video("file:///etc/passwd", opener=opened.append) is False
    assert opened == []
