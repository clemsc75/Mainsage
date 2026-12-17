"""Modèle GRU, entraînement, métriques top 1 / top 3 et sauvegarde."""
import numpy as np
import pytest

torch = pytest.importorskip("torch")

from lsf_engine.dataset import Exemple  # noqa: E402
from lsf_engine.modele import ModeleGRU, charger_modele, sauvegarder_modele  # noqa: E402
from lsf_engine.pretraitement import DIM_REDUITE  # noqa: E402
from lsf_engine.entrainement import Reglages, entrainer, evaluer, precision_topk  # noqa: E402
from lsf_engine.vocabulaire import Vocabulaire  # noqa: E402

LONGUEUR = 16


def jeu(n_par_classe=12, classes=3, graine=0):
    centres = np.random.default_rng(42).normal(size=(classes, 1, DIM_REDUITE)).astype(np.float32) * 2
    rng = np.random.default_rng(graine)
    ex = []
    for c in range(classes):
        centre = centres[c]
        for i in range(n_par_classe):
            x = centre + rng.normal(scale=0.1, size=(LONGUEUR, DIM_REDUITE)).astype(np.float32)
            ex.append(Exemple(x, c, "maison", f"s{i % 2 + 1:02d}"))
    return ex


def test_forme_de_sortie():
    m = ModeleGRU(DIM_REDUITE, nb_classes=5)
    sortie = m(torch.zeros(4, LONGUEUR, DIM_REDUITE))
    assert sortie.shape == (4, 5)


def test_precision_topk():
    logits = torch.tensor([[3.0, 2.0, 1.0, 0.0], [0.0, 1.0, 2.0, 3.0], [1.0, 0.0, 3.0, 2.0]])
    cibles = torch.tensor([0, 2, 3])
    assert precision_topk(logits, cibles, 1) == pytest.approx(1 / 3)
    assert precision_topk(logits, cibles, 3) == pytest.approx(1.0)


def test_entrainement_apprend_un_jeu_separable(tmp_path):
    vocab = Vocabulaire(("a", "b", "c"))
    train, test = jeu(graine=0), jeu(n_par_classe=4, graine=0)
    reglages = Reglages(epoques=60, taille_lot=8, multiplicateur_augmentation=2, graine=0, hidden=32)
    modele = entrainer(train, vocab, reglages)
    mesures = evaluer(modele, test)
    assert mesures["top1"] >= 0.9 and mesures["top3"] == 1.0


def test_sauvegarde_et_rechargement(tmp_path):
    vocab = Vocabulaire(("a", "b", "c"))
    modele = ModeleGRU(DIM_REDUITE, 3, hidden=16)
    chemin = tmp_path / "m.pt"
    sauvegarder_modele(modele, vocab, LONGUEUR, chemin, version="0.3.0")
    m2, v2, longueur, version = charger_modele(chemin)
    assert v2.signes == vocab.signes and longueur == LONGUEUR and version == "0.3.0"
    x = torch.rand(2, LONGUEUR, DIM_REDUITE)
    modele.eval(), m2.eval()
    assert torch.allclose(modele(x), m2(x), atol=1e-6)
