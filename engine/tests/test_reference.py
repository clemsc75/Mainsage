"""Boucle de démonstration affichée pendant l'attente, et composition avec l'image en direct."""
import json

import numpy as np
import pytest

from lsf_engine.enregistrement.reference import BoucleDemo, composer, trouver_demos


def images(n):
    return [np.full((4, 6, 3), i, np.uint8) for i in range(n)]


def test_boucle_suit_le_temps_et_recommence():
    b = BoucleDemo(images(4), fps=2.0)
    b.redemarrer(10.0)
    assert b.image(10.0)[0, 0, 0] == 0
    assert b.image(10.5)[0, 0, 0] == 1
    assert b.image(12.0)[0, 0, 0] == 0  # 4 images à 2 i/s : la boucle dure 2 s


def test_redemarrer_remet_la_boucle_au_debut():
    b = BoucleDemo(images(4), fps=2.0)
    b.redemarrer(0.0)
    assert b.image(1.0)[0, 0, 0] == 2
    b.redemarrer(1.0)
    assert b.image(1.0)[0, 0, 0] == 0


def test_boucle_vide_refusee():
    with pytest.raises(ValueError):
        BoucleDemo([], fps=10.0)


def test_composer_met_la_demo_a_droite_a_la_hauteur_du_direct():
    direct = np.zeros((40, 30, 3), np.uint8)
    demo = np.full((20, 60, 3), 255, np.uint8)
    vue = composer(direct, demo)
    assert vue.shape[0] == 40 and vue.shape[1] > 30
    assert vue[0, 0, 0] == 0 and vue[0, -1, 0] == 255


def test_composer_sans_demo_renvoie_le_direct():
    direct = np.zeros((10, 10, 3), np.uint8)
    assert composer(direct, None) is direct


def test_trouver_demos_cherche_le_mot_dans_le_vocabulaire_parlr(tmp_path):
    (tmp_path / "videos" / "elix").mkdir(parents=True)
    (tmp_path / "videos" / "elix" / "bonjour.webm").write_bytes(b"x")
    (tmp_path / "vocabulaire.json").write_text(
        json.dumps([{"key": "bonjour", "video": "elix/bonjour.webm"},
                    {"key": "merci", "video": "elix/merci.webm"}]), encoding="utf-8")
    assert [p.name for p in trouver_demos(tmp_path, "bonjour")] == ["bonjour.webm"]
    assert trouver_demos(tmp_path, "merci") == []  # fichier absent
    assert trouver_demos(tmp_path, "inconnu") == []


def test_reduire_ramene_a_la_hauteur_max_en_gardant_les_proportions():
    from lsf_engine.enregistrement.reference import reduire

    grande = np.zeros((1920, 1080, 3), np.uint8)
    petite = reduire(grande, 720)
    assert petite.shape == (720, 405, 3)


def test_reduire_laisse_une_petite_image_telle_quelle():
    from lsf_engine.enregistrement.reference import reduire

    image = np.zeros((300, 200, 3), np.uint8)
    assert reduire(image, 720) is image
