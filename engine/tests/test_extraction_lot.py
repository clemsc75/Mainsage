"""Extraction par lot : jeu public (parlr/lsf-data) et enregistrements maison -> .npz + manifeste."""
import json

import cv2
import numpy as np

from lsf_engine.extraction_lot import (
    Clip,
    extraire_lot,
    lister_enregistrements,
    lister_parlr,
)
from lsf_engine.keypoints import DIM_IMAGE
from lsf_engine.vocabulaire import Vocabulaire

from tests.test_keypoints import ExtracteurFaux, ecrire_video


def test_lister_parlr_filtre_sur_le_vocabulaire(tmp_path):
    (tmp_path / "videos" / "jauvert").mkdir(parents=True)
    (tmp_path / "vocabulaire.json").write_text(
        json.dumps(
            [
                {"key": "bonjour", "video": "jauvert/bonjour.webm"},
                {"key": "abbaye", "video": "jauvert/abbaye.webm"},
            ]
        ),
        encoding="utf-8",
    )
    for n in ("bonjour", "abbaye"):
        (tmp_path / "videos" / "jauvert" / f"{n}.webm").touch()
    clips = lister_parlr(tmp_path, Vocabulaire(("bonjour",)))
    assert [c.signe for c in clips] == ["bonjour"]
    assert clips[0].origine == "parlr"
    assert clips[0].chemin == tmp_path / "videos" / "jauvert" / "bonjour.webm"


def test_lister_parlr_ignore_les_fichiers_absents(tmp_path):
    (tmp_path / "videos").mkdir()
    (tmp_path / "vocabulaire.json").write_text(
        json.dumps([{"key": "bonjour", "video": "x/bonjour.webm"}]), encoding="utf-8"
    )
    assert lister_parlr(tmp_path, Vocabulaire(("bonjour",))) == []


def test_lister_enregistrements_lit_meta_jsonl(tmp_path):
    (tmp_path / "videos" / "bonjour").mkdir(parents=True)
    (tmp_path / "videos" / "bonjour" / "s01_001.mp4").touch()
    (tmp_path / "meta.jsonl").write_text(
        json.dumps({"signe": "bonjour", "signeur": "s01", "fichier": "videos/bonjour/s01_001.mp4"}) + "\n",
        encoding="utf-8",
    )
    (c,) = lister_enregistrements(tmp_path)
    assert (c.signe, c.signeur, c.origine) == ("bonjour", "s01", "maison")


def test_extraire_lot_ecrit_npz_et_manifeste(tmp_path):
    v = tmp_path / "bonjour.mp4"
    ecrire_video(v, 5)
    clip = Clip("bonjour", v, "parlr", "parlr")
    sortie = tmp_path / "pts"
    n = extraire_lot([clip], sortie, ExtracteurFaux())
    assert n == 1
    lignes = (sortie / "manifeste.jsonl").read_text(encoding="utf-8").splitlines()
    m = json.loads(lignes[0])
    assert m["signe"] == "bonjour" and m["origine"] == "parlr"
    pts = np.load(sortie / m["fichier"])["points"]
    assert pts.shape == (5, DIM_IMAGE)


def test_extraire_lot_reprend_sans_refaire(tmp_path):
    v = tmp_path / "a.mp4"
    ecrire_video(v, 3)
    clip = Clip("a", v, "maison", "s01")
    ext = ExtracteurFaux()
    assert extraire_lot([clip], tmp_path / "o", ext) == 1
    assert extraire_lot([clip], tmp_path / "o", ext) == 0
    assert ext.appels == 3
    assert len((tmp_path / "o" / "manifeste.jsonl").read_text().splitlines()) == 1


def test_la_progression_compte_les_clips_a_traiter_pas_ceux_deja_faits(tmp_path, caplog):
    import logging

    clips = []
    for nom in ("a", "b", "c"):
        v = tmp_path / f"{nom}.mp4"
        ecrire_video(v, 3)
        clips.append(Clip(nom, v, "maison", "s01"))
    ext = ExtracteurFaux()
    extraire_lot(clips[:1], tmp_path / "o", ext)  # « a » est déjà fait
    with caplog.at_level(logging.INFO):
        extraire_lot(clips, tmp_path / "o", ext)
    progression = [r.getMessage() for r in caplog.records if "/" in r.getMessage()]
    assert progression == ["1/2 b", "2/2 c"]
