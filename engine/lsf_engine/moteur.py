"""Moteur : image -> points clés -> segmentation -> reconnaissance -> message JSON.

    python -m lsf_engine.moteur --modele models/lsf-0.3.0.pt --video demo.mp4 [--debug tcp://127.0.0.1:5556]

Sur fichier vidéo ou webcam, affiche un message JSON par geste reconnu (une ligne).
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from typing import Protocol

import numpy as np

from .debug.publieur import PublieurDebug, TrameDebug
from .errors import MoteurError
from .inference import MessageMoteur, Reconnaisseur, construire_message
from .keypoints import aplatir
from .segmentation import Segment, Segmenteur

log = logging.getLogger(__name__)


class SourcePoints(Protocol):
    def points(self, image_bgr: np.ndarray) -> np.ndarray:
        """Vecteur brut (1662,) des points clés de l'image."""


class PointsMediaPipe:
    def __init__(self, complexite: int = 0) -> None:
        from .keypoints import ExtracteurMediaPipe

        self._ext = ExtracteurMediaPipe(complexite)

    def points(self, image_bgr: np.ndarray) -> np.ndarray:
        import cv2

        return aplatir(self._ext.traiter(cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)))

    def fermer(self) -> None:
        self._ext.fermer()


class Moteur:
    def __init__(
        self,
        source_points: SourcePoints,
        reconnaisseur: Reconnaisseur,
        session_id: str,
        publieur: PublieurDebug,
        segmenteur: Segmenteur | None = None,
    ) -> None:
        self.source_points, self.reco = source_points, reconnaisseur
        self.session_id, self.publieur = session_id, publieur
        self.segmenteur = segmenteur or Segmenteur()
        self._dernieres_probas: list[tuple[str, float]] | None = None

    def traiter_image(self, numero: int, image_bgr: np.ndarray) -> MessageMoteur | None:
        points = self.source_points.points(image_bgr)
        segment = self.segmenteur.pousser(numero, points)
        message = self._reconnaitre(segment) if segment else None
        self.publieur.publier(
            TrameDebug(numero, image_bgr, points, self.segmenteur.en_geste, self._dernieres_probas)
        )
        return message

    def terminer(self) -> MessageMoteur | None:
        segment = self.segmenteur.vider()
        return self._reconnaitre(segment) if segment else None

    def _reconnaitre(self, segment: Segment) -> MessageMoteur:
        resultat = self.reco.predire(segment.points)
        self._dernieres_probas = [(resultat.top.label, resultat.top.p)] + [
            (a.label, a.p) for a in resultat.alternatives
        ]
        return construire_message(
            resultat, self.session_id, segment.premiere_image, segment.derniere_image, self.reco.version
        )


def main(argv: list[str] | None = None) -> int:
    import cv2

    from .modele import charger_modele

    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--modele", type=Path, required=True)
    p.add_argument("--video", default="0", help="fichier vidéo ou indice de webcam")
    p.add_argument("--seuil", type=float, default=0.5, help="confiance minimale (MOT-04)")
    p.add_argument("--debug", default=None, help="adresse ZeroMQ PUB du flux de débogage (ex. tcp://127.0.0.1:5556)")
    p.add_argument("--session", default="rejeu")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    publieur = PublieurDebug(args.debug)
    try:
        modele, vocab, longueur, version = charger_modele(args.modele)
        reco = Reconnaisseur(modele, vocab, longueur, version, args.seuil)
        points = PointsMediaPipe()
        moteur = Moteur(points, reco, args.session, publieur)
        cap = cv2.VideoCapture(int(args.video) if args.video.isdigit() else args.video)
        if not cap.isOpened():
            raise MoteurError(f"Source vidéo illisible : {args.video}")
        n = 0
        try:
            while True:
                ok, image = cap.read()
                if not ok:
                    break
                if (m := moteur.traiter_image(n, image)) is not None:
                    print(m.model_dump_json(), flush=True)
                n += 1
            if (m := moteur.terminer()) is not None:
                print(m.model_dump_json(), flush=True)
        finally:
            cap.release()
            points.fermer()
    except MoteurError as e:
        log.error("%s", e)
        return 1
    finally:
        publieur.fermer()
    return 0


if __name__ == "__main__":
    sys.exit(main())
