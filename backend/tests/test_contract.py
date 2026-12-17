"""Le backend doit rester interchangeable avec le faux serveur (même JSON, mêmes champs)."""
import importlib.util
from pathlib import Path

import pytest

from app import schemas

FAKE = Path(__file__).resolve().parents[2] / "fake-server" / "app" / "schemas.py"
SHARED = ["Candidate", "RecognitionIn", "Translation", "Correction", "SentenceFinal", "GestureState",
          "PidSettings", "Settings", "Source", "Status", "Session"]


@pytest.fixture(scope="module")
def fake():
    if not FAKE.exists():
        pytest.skip("faux serveur absent")
    spec = importlib.util.spec_from_file_location("fake_schemas", FAKE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.parametrize("name", SHARED)
def test_modele_identique_au_faux_serveur(fake, name):  # contrat §5
    assert getattr(schemas, name).model_json_schema() == getattr(fake, name).model_json_schema()
