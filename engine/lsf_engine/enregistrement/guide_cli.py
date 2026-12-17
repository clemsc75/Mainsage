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
from .reference import BoucleDemo, ajuster, charger_demo, composer, panneau_vide, trouver_demos
from .guide import Etat, Guide, Phase
from .historique import parcourir, prochain_code_signeur, signeurs_existants
from .seance import jouer_mot
from .selection import choisir_signe, choisir_signeur
from .session import SessionEnregistrement
from .source_zmq import SourceZmq
from ..journal import configurer_journal

log = logging.getLogger("lsf_engine.enregistrement")
FENETRE = "Enregistreur guide LSF"
# Cadre fixe 9:16 : le recadrage de l'acquisition change de taille d'une image à l'autre et ferait sauter la fenêtre.
LARGEUR, HAUTEUR = 450, 800


def ouvrir_source(origine: str):
    """Ouvre la source d'images : flux ZeroMQ (zmq://...), webcam (indice) ou fichier vidéo."""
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
        vue = ajuster(image, LARGEUR, HAUTEUR)
        h, w = vue.shape[:2]
        echelle = max(w / 640, 0.5)
        if etat.phase is Phase.CAPTURE:
            couleur, titre = (0, 0, 255), "REC  %d" % int(max(etat.restant, 0) + 0.999)
        elif etat.phase is Phase.PAUSE:
            couleur, titre = (0, 200, 0), "Bien. Baisse les mains."
        elif etat.phase is Phase.ATTENTE:
            couleur, titre = (255, 200, 0), "Espace : lancer"
        elif etat.phase is Phase.RELECTURE:
            couleur, titre = (0, 200, 0), "Espace : garder  x : supprimer"
        else:
            couleur, titre = (0, 200, 255), "Prepare-toi : %d" % int(etat.restant + 0.999)
        cv2.rectangle(vue, (0, 0), (w, int(95 * echelle)), (0, 0, 0), -1)
        cv2.putText(vue, _ascii(etat.consigne.texte) if etat.consigne else "", (8, int(28 * echelle)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6 * echelle, (255, 255, 255), 1)
        cv2.putText(vue, titre, (8, int(60 * echelle)), cv2.FONT_HERSHEY_SIMPLEX, 0.9 * echelle, couleur, 2)
        indice = "  v revoir  q quitter" if etat.phase is Phase.ATTENTE else ""
        cv2.putText(vue, "%s  %d/%d%s" % (_ascii(signe), etat.index + 1, etat.total, indice), (8, int(88 * echelle)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6 * echelle, (255, 255, 255), 1)
        if etat.phase is Phase.CAPTURE:
            cv2.circle(vue, (w - 25, 25), 12, (0, 0, 255), -1)
        maintenant = time.monotonic()
        if demo:  # panneau toujours présent, vide pendant la capture : la largeur de la fenêtre ne bouge jamais
            visible = etat.phase in (Phase.ATTENTE, Phase.PREPARATION)
            vue = composer(vue, ajuster(demo.image(maintenant), LARGEUR, HAUTEUR) if visible
                           else panneau_vide(LARGEUR, HAUTEUR))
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
    print(f"\nSigneur {session.signeur_id} - mots (vos exemples / cible {cible}) :")
    for i, s in enumerate(vocab.signes, 1):
        print(f"  {i:2d}) {s:<20} {session.nombre_exemples_signeur(s)}")
    return input("Numéro ou mot à enregistrer, h = historique, s = changer de signeur, Entrée = quitter : ").strip()


def _rejouer(chemin: Path) -> None:
    """Rejoue un exemple enregistré en boucle dans une fenêtre ; q la ferme."""
    import cv2

    boucle = charger_demo(chemin)
    cv2.namedWindow(FENETRE, cv2.WINDOW_NORMAL)
    debut = time.monotonic()
    try:
        while True:
            vue = ajuster(boucle.image(time.monotonic()), LARGEUR, HAUTEUR)
            cv2.putText(vue, "q = fermer", (8, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)
            cv2.imshow(FENETRE, vue)
            if cv2.waitKey(30) & 0xFF == ord("q") or time.monotonic() - debut > 600:
                return
    finally:
        _fermer_fenetre()


def _ouvrir_session(args, vocab: Vocabulaire, signeur: str) -> SessionEnregistrement:
    return SessionEnregistrement(args.racine, vocab, signeur, _demander_consentement(signeur))


def _nouveau_signeur(args) -> str:
    return choisir_signeur(signeurs_existants(args.racine), prochain_code_signeur(args.racine), input, print)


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
    """Point d'entrée de l'enregistreur guidé (fenêtre avec consignes, démonstration et relecture)."""
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--signeur", help="code anonyme du signeur (s01, s02…) ; sans lui, l'outil demande qui enregistre")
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
    configurer_journal("enregistreur")
    try:
        vocab = Vocabulaire.depuis_fichier(args.vocabulaire)
        session = _ouvrir_session(args, vocab, args.signeur or _nouveau_signeur(args))
        source = ouvrir_source(args.source)
        try:
            while reponse := _menu(session, vocab, args.cible):
                if reponse.lower() == "h":
                    parcourir(session, args.points, input, print, _rejouer)
                    continue
                if reponse.lower() == "s":
                    session = _ouvrir_session(args, vocab, _nouveau_signeur(args))
                    continue
                if reponse.isdigit() and not 1 <= int(reponse) <= len(vocab):
                    print("Numéro hors liste.")
                    continue
                if not reponse.isdigit() and reponse.strip().lower() not in vocab.signes:
                    reponse = choisir_signe(reponse.strip().lower(), args.demo, input, print)
                mot, vocab = _choisir(reponse, vocab, args.vocabulaire)
                session.vocabulaire = vocab
                deja = session.nombre_exemples_signeur(mot)
                consignes = plan_consignes(mot, deja, args.cible)
                if not consignes:
                    print(f"« {mot} » a déjà {deja} exemples pour {session.signeur_id}.")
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
