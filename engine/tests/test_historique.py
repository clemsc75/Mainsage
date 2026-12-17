"""Historique des exemples, choix du signeur, recherche d'un signe dans la base parlr."""
import json

import numpy as np

from lsf_engine.enregistrement.historique import (
    lister_exemples, parcourir, prochain_code_signeur, signeurs_existants, suspect,
)
from lsf_engine.enregistrement.session import SessionEnregistrement
from lsf_engine.vocabulaire import Vocabulaire


def session(tmp_path, signeur="s01"):
    return SessionEnregistrement(tmp_path, Vocabulaire(("bonjour", "merci")), signeur, True)


def faire(s, signe, nb=45, fps=15.0, consigne="lent"):
    chemin = s.prochain_chemin(signe)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_bytes(b"x")
    s.enregistrer_meta(signe, chemin, nb_images=nb, fps=fps, consigne=consigne)
    return chemin


def test_lister_exemples_du_signeur_dans_l_ordre_chronologique(tmp_path):
    s1, s2 = session(tmp_path, "s01"), session(tmp_path, "s02")
    faire(s1, "bonjour", consigne="lent")
    faire(s2, "bonjour")
    faire(s1, "merci", consigne="rapide")
    ex = lister_exemples(tmp_path, "s01")
    assert [(e.signe, e.consigne) for e in ex] == [("bonjour", "lent"), ("merci", "rapide")]
    assert ex[0].chemin == tmp_path / "videos" / "bonjour" / "s01_001.mp4"
    assert ex[0].nb_images == 45 and ex[0].fps == 15.0


def test_lister_sans_aucun_enregistrement(tmp_path):
    assert lister_exemples(tmp_path / "vide", "s01") == []


def test_suspect_signale_les_clips_a_peu_d_images(tmp_path):
    s = session(tmp_path)
    faire(s, "bonjour", nb=3, fps=0.8)
    faire(s, "bonjour", nb=45, fps=15.0)
    a, b = lister_exemples(tmp_path, "s01")
    assert suspect(a) and not suspect(b)


def test_signeurs_existants_et_prochain_code(tmp_path):
    faire(session(tmp_path, "s01"), "bonjour")
    faire(session(tmp_path, "s01"), "merci")
    faire(session(tmp_path, "s03"), "bonjour")
    assert signeurs_existants(tmp_path) == {"s01": 2, "s03": 1}
    assert prochain_code_signeur(tmp_path) == "s04"
    assert prochain_code_signeur(tmp_path / "vide") == "s01"


def saisies(*reponses):
    file = list(reponses)
    return lambda invite="": file.pop(0)


def test_parcourir_supprime_un_exemple_apres_confirmation(tmp_path):
    s = session(tmp_path)
    a, b = faire(s, "bonjour"), faire(s, "bonjour")
    sortie = []
    # liste -> exemple 1 -> supprimer -> confirmer -> retour -> quitter
    parcourir(s, None, saisies("1", "x", "o", ""), sortie.append, revoir=lambda c: None)
    assert not a.exists() and b.exists()
    assert any("bonjour" in str(l) for l in sortie)


def test_parcourir_sans_confirmation_ne_supprime_rien(tmp_path):
    s = session(tmp_path)
    a = faire(s, "bonjour")
    parcourir(s, None, saisies("1", "x", "n", ""), lambda *_: None, revoir=lambda c: None)
    assert a.exists()


def test_parcourir_permet_de_revoir_un_exemple(tmp_path):
    s = session(tmp_path)
    a = faire(s, "bonjour")
    vus = []
    parcourir(s, None, saisies("1", "v", ""), lambda *_: None, revoir=vus.append)
    assert vus == [a]


def test_parcourir_supprime_aussi_les_points_cles(tmp_path):
    s = session(tmp_path / "enr")
    a = faire(s, "bonjour")
    points = tmp_path / "points"
    points.mkdir()
    np.savez_compressed(points / "maison__bonjour__s01_001.npz", points=np.zeros((2, 3)))
    (points / "manifeste.jsonl").write_text(
        json.dumps({"signe": "bonjour", "origine": "maison", "signeur": "s01",
                    "fichier": "maison__bonjour__s01_001.npz"}) + "\n", encoding="utf-8")
    parcourir(s, points, saisies("1", "x", "o", ""), lambda *_: None, revoir=lambda c: None)
    assert not a.exists()
    assert not (points / "maison__bonjour__s01_001.npz").exists()
    assert (points / "manifeste.jsonl").read_text() == ""


def test_parcourir_ignore_un_numero_invalide(tmp_path):
    s = session(tmp_path)
    a = faire(s, "bonjour")
    parcourir(s, None, saisies("9", "abc", ""), lambda *_: None, revoir=lambda c: None)
    assert a.exists()
