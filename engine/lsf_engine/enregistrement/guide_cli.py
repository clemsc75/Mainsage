"""Enregistreur guidé : on choisit un mot, l'outil enchaîne les consignes et filme tout seul.

    python -m lsf_engine.enregistrement.guide_cli --signeur s01 --source zmq://tcp://127.0.0.1:5555

Sources : `zmq://<adresse>` (images suivies et recadrées par le module acquisition, qui s'y connecte),
indice de webcam, fichier ou URL RTSP. Chaque capture dure 3 s et s'arrête seule.

Mode manuel (par défaut), touches dans la fenêtre :
  Espace   lance l'exemple (le décompte ne démarre qu'ensuite), puis garde le clip après la relecture
  x        supprime le clip qu'on vient de filmer et refait le même exemple
  v        rejoue le geste de référence (avec --demo)
  q        interrompt le mot (jamais pendant une capture)
`--auto` garde l'ancien déroulé entièrement automatique.
Couche fine (terminal, fenêtre OpenCV) : la logique testée est dans `guide`, `seance` et `session`.
"""
from __future__ import annotations

import argparse
import logging
import sys
import time
import unicodedata
from pathlib import Path

import numpy as np

from ..errors import MoteurError
from ..vocabulaire import Vocabulaire
from .capture import SourceOpenCV
from .cli import _demander_consentement
from .consignes import plan_consignes
from .reference import BoucleDemo, charger_demo, composer, reduire, trouver_demos
from .guide import Etat, Guide, Phase
from .seance import jouer_mot
from .session import SessionEnregistrement
from .source_zmq import SourceZmq

log = logging.getLogger("lsf_engine.enregistrement")
FENETRE = "Enregistreur guide LSF"
HAUTEUR_MAX = 720  # pixels : au-delà, une image recadrée 9:16 déborde de l'écran


def ouvrir_source(origine: str):
    if origine.startswith("zmq://"):
        return SourceZmq(origine[len("zmq://"):], delai_ms=1000)  # court : la fenêtre doit rester réactive
    return SourceOpenCV(int(origine) if origine.isdigit() else origine)


def _ascii(texte: str) -> str:
    """cv2.putText ne sait pas afficher les accents ni les guillemets français."""
    texte = texte.replace("«", '"').replace("»", '"')
    return unicodedata.normalize("NFKD", texte).encode("ascii", "ignore").decode()


def _charger_demo(racine: Path | None, signe: str) -> BoucleDemo | None:
    if racine is None:
        return None
    demos = trouver_demos(racine, signe)
    if not demos:
        print(f"Pas de vidéo de référence pour « {signe} » : seule la consigne est affichée.")
        return None
    return charger_demo(demos[0])


def _afficheur(signe: str, demo: BoucleDemo | None = None, manuel: bool = False):
    import cv2

    cv2.namedWindow(FENETRE, cv2.WINDOW_NORMAL)  # redimensionnable à la souris

    def afficher(etat: Etat, image):
        if image is None:  # rien reçu encore : fenêtre vivante quand même, pour pouvoir quitter avec « q »
            image = np.zeros((270, 480, 3), np.uint8)
            cv2.putText(image, "En attente des images de l'acquisition...", (10, 140),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)
        vue = reduire(image, HAUTEUR_MAX).copy()
        h, w = vue.shape[:2]
        echelle = max(w / 640, 0.5)
        if etat.phase is Phase.CAPTURE:
            couleur, titre = (0, 0, 255), "REC  %.1f s" % max(etat.restant, 0)
        elif etat.phase is Phase.PAUSE:
            couleur, titre = (0, 200, 0), "Bien. Baisse les mains."
        elif etat.phase is Phase.ATTENTE:
            couleur, titre = (255, 200, 0), "Espace = lancer  v = revoir  q = quitter"
        elif etat.phase is Phase.RELECTURE:
            couleur, titre = (0, 200, 0), "Espace = garder  x = supprimer"
        else:
            couleur, titre = (0, 200, 255), "Prepare-toi : %d" % int(etat.restant + 0.999)
        cv2.rectangle(vue, (0, 0), (w, int(95 * echelle)), (0, 0, 0), -1)
        cv2.putText(vue, _ascii(etat.consigne.texte) if etat.consigne else "", (8, int(28 * echelle)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6 * echelle, (255, 255, 255), 1)
        cv2.putText(vue, titre, (8, int(60 * echelle)), cv2.FONT_HERSHEY_SIMPLEX, 0.9 * echelle, couleur, 2)
        cv2.putText(vue, "%s  %d/%d" % (_ascii(signe), etat.index + 1, etat.total), (8, int(88 * echelle)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6 * echelle, (255, 255, 255), 1)
        if etat.phase is Phase.CAPTURE:
            cv2.circle(vue, (w - 25, 25), 12, (0, 0, 255), -1)
        maintenant = time.monotonic()
        if demo and etat.phase in (Phase.ATTENTE, Phase.PREPARATION):
            vue = composer(vue, demo.image(maintenant))
        cv2.imshow(FENETRE, vue)
        touche = cv2.waitKey(1) & 0xFF
        # Aucune touche prise en compte pendant une capture : un geste vers le clavier ne doit jamais être filmé.
        if etat.phase is Phase.CAPTURE:
            return None
        if touche == ord("v") and demo:
            demo.redemarrer(maintenant)
        if touche == ord("q"):
            return "q"
        if manuel and touche in (ord(" "), ord("x")):
            return chr(touche)
        return None

    return afficher


def _fermer_fenetre() -> None:
    """Ferme la fenêtre entre deux mots : sans boucle d'événements (extraction, menu), le bureau la croit
    figée (« ne répond pas ») et propose de la forcer à quitter, ce qui tue tout l'enregistreur."""
    import cv2

    cv2.destroyAllWindows()
    for _ in range(5):  # laisse le système traiter la fermeture
        cv2.waitKey(1)


def _menu(session: SessionEnregistrement, vocab: Vocabulaire, cible: int) -> str:
    compteurs = session.compteurs()
    print("\nMots (nombre d'exemples / cible %d) :" % cible)
    for i, s in enumerate(vocab.signes, 1):
        print(f"  {i:2d}) {s:<20} {compteurs.get(s, 0)}")
    return input("Numéro d'un mot à continuer, ou un nouveau mot (vide pour quitter) : ").strip()


def _choisir(reponse: str, vocab: Vocabulaire, vocab_chemin: Path) -> tuple[str, Vocabulaire]:
    if reponse.isdigit() and 1 <= int(reponse) <= len(vocab):
        return vocab.signes[int(reponse) - 1], vocab
    mot = reponse.strip().lower()
    if mot in vocab.signes:
        return mot, vocab
    vocab = vocab.avec(mot)
    vocab.ecrire(vocab_chemin)
    print(f"Nouveau mot « {mot} » ajouté au vocabulaire.")
    return mot, vocab


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--signeur", required=True, help="code anonyme du signeur (s01, s02…)")
    p.add_argument("--source", default="zmq://tcp://127.0.0.1:5555")
    p.add_argument("--racine", default="data/enregistrements", type=Path)
    p.add_argument("--vocabulaire", default="config/vocabulaire.json", type=Path)
    p.add_argument("--cible", type=int, default=24, help="exemples visés par mot et par signeur (défaut 24)")
    p.add_argument("--preparation", type=float, default=3.0)
    p.add_argument("--duree", type=float, default=3.0)
    p.add_argument("--auto", action="store_true", help="enchaîne les exemples sans attendre le signeur")
    p.add_argument("--demo", type=Path, help="dépôt parlr/lsf-data cloné : rejoue le geste de référence avant chaque exemple")
    p.add_argument("--points", type=Path, help="si donné, extrait les points clés des nouveaux clips ici")
    p.add_argument("--complexite", type=int, default=1, choices=(0, 1, 2))
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    try:
        vocab = Vocabulaire.depuis_fichier(args.vocabulaire)
        session = SessionEnregistrement(args.racine, vocab, args.signeur, _demander_consentement(args.signeur))
        source = ouvrir_source(args.source)
        try:
            while reponse := _menu(session, vocab, args.cible):
                mot, vocab = _choisir(reponse, vocab, args.vocabulaire)
                session.vocabulaire = vocab
                deja = session.nombre_exemples_signeur(mot)
                consignes = plan_consignes(mot, deja, args.cible)
                if not consignes:
                    print(f"« {mot} » a déjà {deja} exemples pour {args.signeur}.")
                    continue
                print(f"\n{len(consignes)} exemples à faire. Regarde la fenêtre"
                      + (" : tout est automatique." if args.auto else " : Espace pour lancer chaque exemple."))
                guide = Guide(mot, consignes, args.preparation, args.duree, manuel=not args.auto)
                demo = _charger_demo(args.demo, mot)
                try:
                    jouer_mot(session, guide, source, afficher=_afficheur(mot, demo, manuel=not args.auto))
                finally:
                    _fermer_fenetre()
                if args.points:
                    _extraire(args)
        finally:
            source.fermer()
            import cv2

            cv2.destroyAllWindows()
    except MoteurError as e:
        log.error("%s", e)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


def _extraire(args) -> None:
    from ..extraction_lot import extraire_lot, lister_enregistrements
    from ..keypoints import ExtracteurMediaPipe

    extracteur = ExtracteurMediaPipe(args.complexite)
    try:
        n = extraire_lot(lister_enregistrements(args.racine), args.points, extracteur)
        log.info("%d clips ajoutés aux points clés (%s)", n, args.points)
    finally:
        extracteur.fermer()


if __name__ == "__main__":
    sys.exit(main())
