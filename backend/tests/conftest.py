from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.config import Config
from app.main import create_app

T0 = datetime(2026, 11, 24, 21, 30, 12, 415000, tzinfo=timezone.utc)
MSG = {  # exemple du cahier des charges §5
    "session_id": "2026-11-24-a", "timestamp": T0.isoformat(), "start_frame": 1840, "end_frame": 1872,
    "top": {"label": "bonjour", "p": 0.71},
    "alternatives": [{"label": "merci", "p": 0.18}, {"label": "au revoir", "p": 0.06}],
    "model_version": "0.3.0",
}


@pytest.fixture(autouse=True)
def _logs_isoles(tmp_path, monkeypatch):
    """Les tests n'écrivent jamais dans le vrai dossier de logs."""
    monkeypatch.setenv("MAINSAGE_LOG_DIR", str(tmp_path / "logs"))


class FakeClock:
    """Horloge réglable : les tests de latence et d'activité du moteur n'attendent jamais."""

    def __init__(self, start=T0):
        self.t = start

    def __call__(self):
        return self.t

    def advance(self, seconds):
        self.t += timedelta(seconds=seconds)


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def config(tmp_path):
    return Config(db_url=f"sqlite:///{tmp_path / 'test.db'}", upload_dir=tmp_path / "uploads", max_upload_mb=1)


@pytest.fixture
def camera():
    """Sonde MediaMTX simulée : liste d'un booléen modifiable."""
    state = {"up": True}
    return state


@pytest.fixture
def client(config, clock, camera):
    with TestClient(create_app(config, clock=clock, camera_probe=lambda: camera["up"])) as c:
        yield c
