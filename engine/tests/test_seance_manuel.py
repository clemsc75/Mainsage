"""Séance manuelle : le signeur lance, relit, garde ou supprime chaque exemple."""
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


def ecrire_faux(chemin, images, fps):
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_bytes(b"x")


def preparer(tmp_path, n=2):
    session = SessionEnregistrement(tmp_path, Vocabulaire(("bonjour",)), "s01", True)
    guide = Guide("bonjour", plan_consignes("bonjour", 0, n), preparation=1.0, duree=1.0, manuel=True)
    return session, guide


def touches(*reponses):
    """Renvoie la touche donnée une fois par phase d'attente ou de relecture, puis None."""
    file = list(reponses)

    def afficher(etat, image):
        if etat.phase in (Phase.ATTENTE, Phase.RELECTURE) and file:
            return file.pop(0)
        return None

    return afficher


def metas(tmp_path):
    f = tmp_path / "meta.jsonl"
    return [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines()] if f.exists() else []


def test_rien_n_est_enregistre_tant_que_le_signeur_n_a_pas_lance(tmp_path):
    session, guide = preparer(tmp_path)
    n = jouer_mot(session, guide, Source(), horloge=Horloge(), afficher=touches(None, None, "q"),
                  ecrire=ecrire_faux)
    assert n == 0 and metas(tmp_path) == []


def test_lancer_puis_garder_enregistre_chaque_exemple(tmp_path):
    session, guide = preparer(tmp_path, 2)
    n = jouer_mot(session, guide, Source(), horloge=Horloge(),
                  afficher=touches(" ", " ", " ", " "), ecrire=ecrire_faux)
    assert n == 2
    assert [m["fichier"] for m in metas(tmp_path)] == ["videos/bonjour/s01_001.mp4", "videos/bonjour/s01_002.mp4"]


def test_supprimer_efface_le_clip_et_sa_ligne_puis_refait_le_meme_exemple(tmp_path):
    session, guide = preparer(tmp_path, 1)
    # lancer, supprimer, relancer, garder
    n = jouer_mot(session, guide, Source(), horloge=Horloge(),
                  afficher=touches(" ", "x", " ", " "), ecrire=ecrire_faux)
    assert n == 1
    assert len(metas(tmp_path)) == 1
    assert [p.name for p in (tmp_path / "videos" / "bonjour").glob("*.mp4")] == ["s01_001.mp4"]
    assert metas(tmp_path)[0]["consigne"] == "lent"


def test_apres_suppression_est_appele_avec_le_chemin(tmp_path):
    session, guide = preparer(tmp_path, 1)
    vus = []
    jouer_mot(session, guide, Source(), horloge=Horloge(), afficher=touches(" ", "x", "q"),
              ecrire=ecrire_faux, apres_suppression=vus.append)
    assert [p.name for p in vus] == ["s01_001.mp4"]


def test_quitter_pendant_la_relecture_garde_le_clip_deja_fait(tmp_path):
    session, guide = preparer(tmp_path, 3)
    n = jouer_mot(session, guide, Source(), horloge=Horloge(), afficher=touches(" ", "q"), ecrire=ecrire_faux)
    assert n == 1 and len(metas(tmp_path)) == 1


def test_la_relecture_affiche_les_images_du_clip(tmp_path):
    session, guide = preparer(tmp_path, 1)
    vues = []

    def afficher(etat, image):
        if etat.phase is Phase.RELECTURE:
            vues.append(image)
            return "q" if len(vues) > 3 else None
        return " " if etat.phase is Phase.ATTENTE else None

    jouer_mot(session, guide, Source(), horloge=Horloge(), afficher=afficher, ecrire=ecrire_faux)
    assert len(vues) > 3 and all(v is not None and v.shape == (8, 6, 3) for v in vues)


def test_une_source_muette_pendant_l_attente_ne_plante_pas_et_on_peut_quitter(tmp_path):
    from lsf_engine.errors import AucuneImageError

    class Muette:
        def lire(self):
            raise AucuneImageError("rien")

        def fermer(self):
            pass

    session, guide = preparer(tmp_path, 1)
    vues = []

    def afficher(etat, image):
        vues.append(image)
        return "q" if len(vues) >= 3 else None

    n = jouer_mot(session, guide, Muette(), horloge=Horloge(), afficher=afficher, ecrire=ecrire_faux)
    assert n == 0 and vues == [None, None, None]


def test_l_attente_garde_la_derniere_image_recue(tmp_path):
    from lsf_engine.errors import AucuneImageError

    class Intermittente:
        def __init__(self):
            self.n = 0

        def lire(self):
            self.n += 1
            if self.n == 1:
                return np.ones((8, 6, 3), np.uint8)
            raise AucuneImageError("rien")

        def fermer(self):
            pass

    session, guide = preparer(tmp_path, 1)
    vues = []

    def afficher(etat, image):
        vues.append(image)
        return "q" if len(vues) >= 3 else None

    jouer_mot(session, guide, Intermittente(), horloge=Horloge(), afficher=afficher, ecrire=ecrire_faux)
    assert vues[0] is not None and vues[1] is vues[0] and vues[2] is vues[0]
