"""Suppression d'un exemple et nettoyage d'un signeur."""
import json

import numpy as np

from lsf_engine.enregistrement.nettoyage import purger
from lsf_engine.enregistrement.session import SessionEnregistrement
from lsf_engine.vocabulaire import Vocabulaire


def faire_clip(session, signe, fichier_octets=b"x"):
    chemin = session.prochain_chemin(signe)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_bytes(fichier_octets)
    session.enregistrer_meta(signe, chemin, nb_images=30, fps=10.0, consigne="lent")
    return chemin


def session(tmp_path, signeur="s01"):
    return SessionEnregistrement(tmp_path, Vocabulaire(("bonjour", "merci")), signeur, True)


def lignes(tmp_path):
    f = tmp_path / "meta.jsonl"
    return [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]


def test_supprimer_retire_le_fichier_et_seulement_sa_ligne(tmp_path):
    s = session(tmp_path)
    a, b = faire_clip(s, "bonjour"), faire_clip(s, "bonjour")
    s.supprimer(a)
    assert not a.exists() and b.exists()
    assert [m["fichier"] for m in lignes(tmp_path)] == ["videos/bonjour/s01_002.mp4"]


def test_le_numero_suivant_ne_reutilise_pas_un_numero_encore_present(tmp_path):
    s = session(tmp_path)
    a, b = faire_clip(s, "bonjour"), faire_clip(s, "bonjour")
    s.supprimer(a)
    assert s.prochain_chemin("bonjour").name == "s01_003.mp4"


def test_supprimer_le_dernier_libere_son_numero(tmp_path):
    s = session(tmp_path)
    faire_clip(s, "bonjour")
    b = faire_clip(s, "bonjour")
    s.supprimer(b)
    assert s.prochain_chemin("bonjour").name == "s01_002.mp4"


def test_supprimer_un_clip_sans_ligne_de_meta_ne_plante_pas(tmp_path):
    s = session(tmp_path)
    c = tmp_path / "videos" / "bonjour" / "s01_009.mp4"
    c.parent.mkdir(parents=True)
    c.write_bytes(b"x")
    s.supprimer(c)
    assert not c.exists()


def preparer_points(tmp_path, signeur, signe, numero):
    sortie = tmp_path / "points"
    sortie.mkdir(exist_ok=True)
    nom = f"maison__{signe}__{signeur}_{numero:03d}.npz"
    np.savez_compressed(sortie / nom, points=np.zeros((2, 3)))
    with (sortie / "manifeste.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"signe": signe, "origine": "maison", "signeur": signeur, "fichier": nom}) + "\n")
    return sortie


def test_purger_un_signeur_efface_clips_meta_et_points_sans_toucher_aux_autres(tmp_path):
    racine = tmp_path / "enr"
    s1, s2 = session(racine, "s01"), session(racine, "s02")
    faire_clip(s1, "bonjour")
    faire_clip(s1, "merci")
    autre = faire_clip(s2, "bonjour")
    points = preparer_points(racine, "s01", "bonjour", 1)
    preparer_points(racine, "s02", "bonjour", 1)
    n = purger(racine, "s01", points=points)
    assert n == 2
    assert [m["signeur"] for m in lignes(racine)] == ["s02"] and autre.exists()
    reste = [json.loads(l)["signeur"] for l in (points / "manifeste.jsonl").read_text().splitlines()]
    assert reste == ["s02"]
    assert not (points / "maison__bonjour__s01_001.npz").exists()
    assert (points / "maison__bonjour__s02_001.npz").exists()


def test_purger_un_mot_laisse_les_autres_mots(tmp_path):
    racine = tmp_path / "enr"
    s = session(racine)
    faire_clip(s, "bonjour")
    merci = faire_clip(s, "merci")
    assert purger(racine, "s01", mot="bonjour") == 1
    assert merci.exists() and [m["signe"] for m in lignes(racine)] == ["merci"]


def test_purger_sans_rien_a_effacer_renvoie_zero(tmp_path):
    assert purger(tmp_path / "vide", "s01") == 0
