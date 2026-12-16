"""Jeu de données : préparation, augmentation, séparation entraînement / test."""
import json

import numpy as np

from lsf_engine.augmentation import augmenter
from lsf_engine.dataset import Exemple, charger_exemples, preparer, separer
from lsf_engine.keypoints import DIM_IMAGE
from lsf_engine.pretraitement import DIM_REDUITE
from lsf_engine.vocabulaire import Vocabulaire

LONGUEUR = 32


def brut(t=20, graine=0):
    seq = np.random.default_rng(graine).random((t, DIM_IMAGE)).astype(np.float32)
    seq[:, 11 * 4 : 11 * 4 + 3] += 1.0  # épaules distinctes
    return seq


def test_preparer_donne_une_forme_fixe():
    assert preparer(brut(20), LONGUEUR).shape == (LONGUEUR, DIM_REDUITE)
    assert preparer(brut(90), LONGUEUR).shape == (LONGUEUR, DIM_REDUITE)


def test_augmenter_garde_la_forme_et_change_la_sequence():
    x = preparer(brut(), LONGUEUR)
    y = augmenter(x, np.random.default_rng(1))
    assert y.shape == x.shape and y.dtype == np.float32
    assert not np.allclose(x, y)


def test_augmenter_est_reproductible_avec_la_meme_graine():
    x = preparer(brut(), LONGUEUR)
    assert np.array_equal(augmenter(x, np.random.default_rng(3)), augmenter(x, np.random.default_rng(3)))


def test_augmenter_ne_cree_pas_de_main_la_ou_il_n_y_en_a_pas():
    x = preparer(brut(), LONGUEUR)
    debut = 33 * 3
    x[:, debut : debut + 63] = 0
    y = augmenter(x, np.random.default_rng(2))
    assert not y[:, debut : debut + 63].any()


def test_charger_exemples_lit_le_manifeste(tmp_path):
    vocab = Vocabulaire(("bonjour", "merci"))
    np.savez_compressed(tmp_path / "a.npz", points=brut())
    np.savez_compressed(tmp_path / "b.npz", points=brut(graine=1))
    lignes = [
        {"signe": "bonjour", "origine": "parlr", "signeur": "parlr", "fichier": "a.npz"},
        {"signe": "hors-vocabulaire", "origine": "parlr", "signeur": "parlr", "fichier": "b.npz"},
    ]
    (tmp_path / "manifeste.jsonl").write_text("\n".join(json.dumps(l) for l in lignes), encoding="utf-8")
    ex = charger_exemples(tmp_path, vocab, LONGUEUR)
    assert len(ex) == 1
    assert ex[0].classe == 0 and ex[0].x.shape == (LONGUEUR, DIM_REDUITE)


def test_separer_met_les_signeurs_de_test_a_part():
    x = np.zeros((LONGUEUR, DIM_REDUITE), np.float32)
    ex = [Exemple(x, 0, "parlr", "parlr"), Exemple(x, 0, "maison", "s01"), Exemple(x, 1, "maison", "s02")]
    train, test = separer(ex, signeurs_test={"s02"})
    assert [e.signeur for e in train] == ["parlr", "s01"]
    assert [e.signeur for e in test] == ["s02"]
