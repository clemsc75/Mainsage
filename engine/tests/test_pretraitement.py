"""Prétraitement des séquences de points clés : réduction, normalisation, ré-échantillonnage."""
import numpy as np

from lsf_engine.keypoints import DIM_IMAGE
from lsf_engine.pretraitement import DIM_REDUITE, normaliser, reduire, reechantillonner


def sequence(t=10, graine=0):
    return np.random.default_rng(graine).random((t, DIM_IMAGE)).astype(np.float32)


def test_reduire_garde_pose_mains_et_visage_utile():
    r = reduire(sequence(5))
    assert r.shape == (5, DIM_REDUITE)


def test_reechantillonner_donne_longueur_fixe():
    for t in (1, 7, 32, 90):
        assert reechantillonner(np.ones((t, 4), np.float32), 32).shape == (32, 4)


def test_reechantillonner_conserve_les_extremites():
    seq = np.arange(10, dtype=np.float32).reshape(10, 1)
    r = reechantillonner(seq, 5)
    assert r[0, 0] == 0 and r[-1, 0] == 9


def test_normaliser_invariant_a_la_translation_et_a_l_echelle():
    base = reduire(sequence(8))
    # la pose occupe les 33 premiers points (x, y, z) de la version réduite
    transformee = base.copy().reshape(8, -1, 3)
    transformee = transformee * 2.5 + 0.3
    transformee = transformee.reshape(8, -1)
    assert np.allclose(normaliser(base), normaliser(transformee), atol=1e-4)


def test_normaliser_laisse_les_zeros_des_mains_absentes():
    seq = reduire(sequence(4))
    debut_main = 33 * 3
    seq[:, debut_main : debut_main + 63] = 0
    n = normaliser(seq)
    assert not n[:, debut_main : debut_main + 63].any()
