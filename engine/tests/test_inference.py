"""MOT-03 / MOT-04 : mot le plus probable, alternatives, seuil de confiance, message JSON."""
import json

import numpy as np
import pytest

torch = pytest.importorskip("torch")

from lsf_engine.errors import ConfigurationError  # noqa: E402
from lsf_engine.inference import NON_RECONNU, Reconnaisseur, construire_message  # noqa: E402
from lsf_engine.keypoints import DIM_IMAGE  # noqa: E402
from lsf_engine.modele import ModeleGRU  # noqa: E402
from lsf_engine.pretraitement import DIM_REDUITE  # noqa: E402
from lsf_engine.vocabulaire import Vocabulaire  # noqa: E402

VOCAB = Vocabulaire(("bonjour", "merci", "oui", "non", "pardon"))


class ModeleFixe(torch.nn.Module):
    """Renvoie toujours les mêmes logits : permet de tester la logique autour du modèle."""

    def __init__(self, logits):
        super().__init__()
        self.logits = torch.tensor([logits], dtype=torch.float32)

    def forward(self, x):
        return self.logits.repeat(x.shape[0], 1)


def sequence(t=20):
    s = np.random.default_rng(0).random((t, DIM_IMAGE)).astype(np.float32)
    s[:, 11 * 4 : 11 * 4 + 3] += 1.0
    return s


def reco(logits, seuil=0.5):
    return Reconnaisseur(ModeleFixe(logits), VOCAB, longueur=16, version="0.3.0", seuil=seuil)


def test_top_et_au_moins_trois_alternatives_triees():
    r = reco([5.0, 3.0, 2.0, 1.0, 0.0]).predire(sequence())
    assert r.top.label == "bonjour"
    assert [a.label for a in r.alternatives] == ["merci", "oui", "non"]
    probas = [r.top.p] + [a.p for a in r.alternatives]
    assert probas == sorted(probas, reverse=True)
    assert 0 < sum(probas) <= 1.0001


def test_sous_le_seuil_signe_non_reconnu_mais_alternatives_conservees():
    r = reco([1.0, 0.9, 0.8, 0.7, 0.6], seuil=0.5).predire(sequence())
    assert r.top.label == NON_RECONNU
    assert len(r.alternatives) >= 3


def test_vocabulaire_trop_petit_refuse():
    with pytest.raises(ConfigurationError):
        Reconnaisseur(ModeleFixe([1.0, 0.0, 0.0]), Vocabulaire(("a", "b", "c")), 16, "0.3.0", 0.5)


def test_message_json_au_format_du_cahier_des_charges():
    r = reco([5.0, 3.0, 2.0, 1.0, 0.0]).predire(sequence())
    m = construire_message(r, session_id="2026-12-11-a", premiere_image=1840, derniere_image=1872, version="0.3.0")
    d = json.loads(m.model_dump_json(exclude_none=True))
    assert set(d) == {"session_id", "timestamp", "start_frame", "end_frame", "top", "alternatives", "model_version"}
    assert d["start_frame"] == 1840 and d["end_frame"] == 1872
    assert d["top"]["label"] == "bonjour" and len(d["alternatives"]) == 3
    assert d["model_version"] == "0.3.0"
    assert d["timestamp"].endswith("Z")


def test_modele_reel_donne_une_distribution():
    m = ModeleGRU(DIM_REDUITE, len(VOCAB), hidden=8)
    r = Reconnaisseur(m, VOCAB, 16, "0.3.0", seuil=0.0).predire(sequence())
    assert r.top.label in VOCAB.signes


def test_message_avec_horodatage_de_l_image():
    r = reco([5.0, 3.0, 2.0, 1.0, 0.0]).predire(sequence())
    m = construire_message(r, "s", 1, 2, "0.3.0", horodatage_image=1_000.5)
    assert json.loads(m.model_dump_json(exclude_none=True))["frame_timestamp"] == "1970-01-01T00:16:40.500Z"
