import pytest


@pytest.fixture(autouse=True)
def _logs_isoles(tmp_path, monkeypatch):
    """Les tests n'écrivent jamais dans le vrai dossier de logs."""
    monkeypatch.setenv("MAINSAGE_LOG_DIR", str(tmp_path / "logs"))
