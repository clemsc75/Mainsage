"""Séance guidée complète avec source, horloge et écriture factices."""
import json

import numpy as np

from lsf_engine.enregistrement.consignes import plan_consignes
from lsf_engine.enregistrement.guide import Guide, Phase
from lsf_engine.enregistrement.seance import jouer_mot
from lsf_engine.enregistrement.session import SessionEnregistrement
from lsf_engine.vocabulaire import Vocabulaire


class Horloge:
    def __init__(self, pas=0.1):
        self.t, self.pas = 0.0, pas

    def __call__(self):
        self.t += self.pas
        return self.t


class Source:
    def lire(self):
        return np.zeros((8, 6, 3), np.uint8)

    def fermer(self):
        pass


def preparer(tmp_path, n=2):
    session = SessionEnregistrement(tmp_path, Vocabulaire(("bonjour",)), "s01", True)
    guide = Guide("bonjour", plan_consignes("bonjour", 0, n), preparation=1.0, duree=3.0, pause=0.5)
    return session, guide


def ecrire_faux(chemin, images, fps):
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_bytes(b"x")
    ecrire_faux.appels.append((chemin.name, len(images), fps))


def test_enregistre_un_clip_par_consigne_avec_metadonnees(tmp_path):
    ecrire_faux.appels = []
    session, guide = preparer(tmp_path, 2)
    n = jouer_mot(session, guide, Source(), horloge=Horloge(), afficher=lambda e, i: None, ecrire=ecrire_faux)
    assert n == 2
    metas = [json.loads(l) for l in (tmp_path / "meta.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [m["consigne"] for m in metas] == ["lent", "normal"]
    assert [m["fichier"] for m in metas] == ["videos/bonjour/s01_001.mp4", "videos/bonjour/s01_002.mp4"]
    assert all(28 <= nb <= 32 for _, nb, _ in ecrire_faux.appels)
    assert all(9.0 <= fps <= 11.0 for _, _, fps in ecrire_faux.appels)  # 0,1 s par image -> 10 i/s


def test_le_clip_dure_3_secondes_sans_intervention(tmp_path):
    ecrire_faux.appels = []
    session, guide = preparer(tmp_path, 1)
    jouer_mot(session, guide, Source(), horloge=Horloge(0.05), afficher=lambda e, i: None, ecrire=ecrire_faux)
    assert 55 <= ecrire_faux.appels[0][1] <= 61


def test_affiche_chaque_phase(tmp_path):
    ecrire_faux.appels = []
    session, guide = preparer(tmp_path, 1)
    phases = set()
    jouer_mot(session, guide, Source(), horloge=Horloge(), afficher=lambda e, i: phases.add(e.phase),
              ecrire=ecrire_faux)
    assert {Phase.PREPARATION, Phase.CAPTURE, Phase.PAUSE} <= phases


def test_quitter_pendant_la_preparation_arrete_sans_clip_partiel(tmp_path):
    ecrire_faux.appels = []
    session, guide = preparer(tmp_path, 3)
    n = jouer_mot(session, guide, Source(), horloge=Horloge(), afficher=lambda e, i: "q", ecrire=ecrire_faux)
    assert n == 0 and ecrire_faux.appels == []


def test_apres_clip_est_appele_avec_le_chemin(tmp_path):
    ecrire_faux.appels = []
    session, guide = preparer(tmp_path, 1)
    vus = []
    jouer_mot(session, guide, Source(), horloge=Horloge(), afficher=lambda e, i: None, ecrire=ecrire_faux,
              apres_clip=vus.append)
    assert len(vus) == 1 and vus[0].name == "s01_001.mp4"


def test_le_decompte_de_capture_descend_pendant_le_film(tmp_path):
    ecrire_faux.appels = []
    session, guide = preparer(tmp_path, 1)  # capture de 3 s
    restants = []
    jouer_mot(session, guide, Source(), horloge=Horloge(0.1),
              afficher=lambda e, i: restants.append(e.restant) if e.phase is Phase.CAPTURE else None,
              ecrire=ecrire_faux)
    assert restants[0] > 2.5 and restants[-1] < 0.5
    assert restants == sorted(restants, reverse=True) and len(set(restants)) > 10
