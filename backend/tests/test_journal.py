import json
import logging
from pathlib import Path

import pytest

from app.journal import configurer_journal


@pytest.mark.skipif(not (Path(__file__).resolve().parents[2] / "mainsage_logs").is_dir(),
                    reason="module partagé mainsage_logs pas encore fusionné")
def test_configurer_journal_ecrit_dans_le_dossier_commun(tmp_path, monkeypatch):
    monkeypatch.setenv("MAINSAGE_LOG_DIR", str(tmp_path))
    racine = logging.getLogger()
    avant = racine.handlers[:]
    try:
        configurer_journal("backend")
        logging.getLogger("mainsage.test").warning("essai rtsp://u:p@cam/x")
    finally:
        for h in racine.handlers[:]:
            if h not in avant:
                racine.removeHandler(h)
                h.close()
    ligne = json.loads((tmp_path / "backend.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert ligne["source"] == "backend" and "u:p" not in ligne["msg"]
