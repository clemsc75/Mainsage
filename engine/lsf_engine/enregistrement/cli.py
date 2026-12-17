"""Outil d'enregistrement en ligne de commande (fenêtre OpenCV).

    python -m lsf_engine.enregistrement.cli --signeur s01 --source 0

Touches : n / p = signe suivant / précédent, ESPACE = compte à rebours puis
enregistrement, q = quitter. Couche fine (affichage, clavier) : la logique testée
est dans `session` et `capture`.
"""
from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path

from ..errors import MoteurError
from ..vocabulaire import Vocabulaire
from .capture import EcrivainOpenCV, SourceOpenCV, enregistrer_exemple
from .session import SessionEnregistrement
from ..journal import configurer_journal

log = logging.getLogger("lsf_engine.enregistrement")

COMPTE_A_REBOURS_S = 2
DUREE_S = 3.0


def _source(origine: str) -> SourceOpenCV:
    return SourceOpenCV(int(origine) if origine.isdigit() else origine)


def _demander_consentement(signeur: str) -> bool:
    print(
        f"\nLe signeur {signeur} a-t-il donné son consentement ÉCRIT à être filmé "
        "pour l'entraînement du modèle ?"
    )
    return input("Tape « oui » pour confirmer : ").strip().lower() == "oui"


class _SourceAffichee:
    """Enveloppe une source pour afficher chaque image pendant l'enregistrement."""

    def __init__(self, source: SourceOpenCV, legende: str) -> None:
        self.source, self.legende = source, legende

    def lire(self):
        import cv2

        image = self.source.lire()
        if image is not None:
            vue = image.copy()
            cv2.putText(vue, self.legende, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)
            cv2.imshow("Enregistreur LSF", vue)
            cv2.waitKey(1)
        return image

    def fermer(self) -> None:
        pass


def boucle(session: SessionEnregistrement, source: SourceOpenCV) -> None:
    """Boucle interactive de l'enregistreur : affiche la source et enregistre un clip à chaque commande clavier."""
    import cv2

    signes = session.vocabulaire.signes
    i = 0
    while True:
        image = source.lire()
        if image is None:
            raise MoteurError("Fin du flux vidéo.")
        total = sum(1 for _ in (session.racine / "videos").rglob(f"{session.signeur_id}_*.mp4"))
        vue = image.copy()
        cv2.putText(vue, f"{signes[i]}  (ESPACE: filmer, n/p: signe, q: quitter)", (10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
        cv2.putText(vue, f"{total} exemples enregistres", (10, 60),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
        cv2.imshow("Enregistreur LSF", vue)
        touche = cv2.waitKey(1) & 0xFF
        if touche == ord("q"):
            return
        if touche == ord("n"):
            i = (i + 1) % len(signes)
        elif touche == ord("p"):
            i = (i - 1) % len(signes)
        elif touche == ord(" "):
            debut = time.time()
            while (reste := COMPTE_A_REBOURS_S - (time.time() - debut)) > 0:
                img = source.lire()
                if img is not None:
                    cv2.putText(img, str(int(reste) + 1), (img.shape[1] // 2 - 20, img.shape[0] // 2),
                                cv2.FONT_HERSHEY_SIMPLEX, 4, (0, 0, 255), 6)
                    cv2.imshow("Enregistreur LSF", img)
                    cv2.waitKey(1)
            chemin = session.prochain_chemin(signes[i])
            nb = int(DUREE_S * source.fps)
            ecrivain = EcrivainOpenCV(chemin, source.fps, source.taille)
            n = enregistrer_exemple(_SourceAffichee(source, "REC"), ecrivain, nb)
            session.enregistrer_meta(signes[i], chemin, nb_images=n, fps=source.fps)
            log.info("Enregistré %s (%d images)", chemin, n)


def main(argv: list[str] | None = None) -> int:
    """Point d'entrée de l'enregistreur simple (signeur, source, racine, vocabulaire)."""
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--signeur", required=True, help="code anonyme du signeur (s01, s02…)")
    p.add_argument("--source", default="0", help="indice de webcam ou fichier vidéo (défaut 0)")
    p.add_argument("--racine", default="data/enregistrements", type=Path)
    p.add_argument("--vocabulaire", default="config/vocabulaire.json", type=Path)
    args = p.parse_args(argv)
    configurer_journal("enregistreur")
    try:
        session = SessionEnregistrement(
            args.racine,
            Vocabulaire.depuis_fichier(args.vocabulaire),
            args.signeur,
            _demander_consentement(args.signeur),
        )
        source = _source(args.source)
        try:
            boucle(session, source)
        finally:
            source.fermer()
    except MoteurError as e:
        log.error("%s", e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
