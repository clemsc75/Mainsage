"""Envoi des messages du moteur au backend (HTTP POST, JSON)."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from lsf_engine.errors import PublicationError
from lsf_engine.publication import PublieurBackend


def serveur(code=201):
    recu = []

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            recu.append((self.path, self.headers["Content-Type"], self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(code)
            self.end_headers()

        def log_message(self, *a):
            pass

    s = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s, recu


def test_poste_le_json_tel_quel():
    s, recu = serveur()
    try:
        PublieurBackend(f"http://127.0.0.1:{s.server_port}/api/recognitions").publier('{"a": 1}')
    finally:
        s.shutdown()
    assert recu[0][0] == "/api/recognitions"
    assert recu[0][1] == "application/json"
    assert json.loads(recu[0][2]) == {"a": 1}


def test_refus_du_backend_est_une_erreur_explicite():
    s, _ = serveur(code=422)
    try:
        with pytest.raises(PublicationError, match="422"):
            PublieurBackend(f"http://127.0.0.1:{s.server_port}/x").publier("{}")
    finally:
        s.shutdown()


def test_backend_injoignable_est_une_erreur_explicite():
    with pytest.raises(PublicationError):
        PublieurBackend("http://127.0.0.1:9/x", delai=0.5).publier("{}")


def test_url_non_http_refusee():
    with pytest.raises(PublicationError):
        PublieurBackend("file:///etc/passwd")
