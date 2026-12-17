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
from .errors import MoteurError, PublicationError
from .inference import MessageMoteur, Reconnaisseur, construire_message
from .keypoints import aplatir
from .publication import PublieurBackend
from .segmentation import Segment, Segmenteur
from .journal import configurer_journal

log = logging.getLogger(__name__)


class SourcePoints(Protocol):
    """Interface qui transforme une image en vecteur de points clés."""
    def points(self, image_bgr: np.ndarray) -> np.ndarray:
        """Vecteur brut (1662,) des points clés de l'image."""


class PointsMediaPipe:
    """Source de points clés basée sur MediaPipe."""
    def __init__(self, complexite: int = 0) -> None:
        from .keypoints import ExtracteurMediaPipe

        self._ext = ExtracteurMediaPipe(complexite)

    def points(self, image_bgr: np.ndarray) -> np.ndarray:
        """Points clés bruts de l'image BGR."""
        import cv2

        return aplatir(self._ext.traiter(cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)))

    def fermer(self) -> None:
        """Libère MediaPipe."""
        self._ext.fermer()

HISTORIQUE_HORODATAGES = 600  # images dont on garde l'horodatage (un geste dure bien moins)


class Moteur:
    """Chaîne de reconnaissance : points clés, segmentation du geste, reconnaissance, publication."""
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
        self._horodatages: dict[int, float] = {}

    def traiter_image(self, numero: int, image_bgr: np.ndarray, horodatage: float | None = None) -> MessageMoteur | None:
        """Traite une image ; renvoie un message quand un geste vient de se terminer et d'être reconnu, sinon None."""
        if horodatage is not None:
            self._horodatages[numero] = horodatage
            self._horodatages.pop(numero - HISTORIQUE_HORODATAGES, None)
        points = self.source_points.points(image_bgr)
        hauteur, largeur = image_bgr.shape[:2]
        segment = self.segmenteur.pousser(numero, points, ratio=largeur / hauteur)
        message = self._reconnaitre(segment) if segment else None
        self.publieur.publier(
            TrameDebug(numero, image_bgr, points, self.segmenteur.en_geste, self._dernieres_probas)
        )
        return message

    def terminer(self) -> MessageMoteur | None:
        """Reconnaît le geste encore en cours à la fin du flux, s'il y en a un."""
        segment = self.segmenteur.vider()
        return self._reconnaitre(segment) if segment else None

    def _reconnaitre(self, segment: Segment) -> MessageMoteur:
        resultat = self.reco.predire(segment.points)
        self._dernieres_probas = [(resultat.top.label, resultat.top.p)] + [
            (a.label, a.p) for a in resultat.alternatives
        ]
        return construire_message(
            resultat, self.session_id, segment.premiere_image, segment.derniere_image, self.reco.version,
            horodatage_image=self._horodatages.get(segment.derniere_image),
        )


class _Sortie:
    """Affiche chaque message et, si demandé, l'envoie au backend ; un échec d'envoi est journalisé, pas fatal."""

    def __init__(self, publieur: PublieurBackend | None) -> None:
        self.publieur = publieur

    def emettre(self, message: MessageMoteur) -> None:
        texte = message.model_dump_json(exclude_none=True)
        print(texte, flush=True)
        if self.publieur:
            try:
                self.publieur.publier(texte)
            except PublicationError as e:
                log.error("%s", e)


def _flux_video(origine: str, cv2):
    cap = cv2.VideoCapture(int(origine) if origine.isdigit() else origine)
    if not cap.isOpened():
        raise MoteurError(f"Source vidéo illisible : {origine}")
    try:
        n = 0
        while (lu := cap.read())[0]:
            yield n, lu[1], None
            n += 1
    finally:
        cap.release()


def _flux_zmq(endpoint: str):
    """Images de l'acquisition : numéro et horodatage viennent de son en-tête."""
    from .enregistrement.source_zmq import SourceZmq

    source = SourceZmq(endpoint, delai_ms=60_000)
    try:
        while True:
            image = source.lire()
            yield source.dernier_numero, image, source.dernier_horodatage
    finally:
        source.fermer()


def main(argv: list[str] | None = None) -> int:
    """Point d'entrée du moteur : lit les images de l'acquisition, reconnaît les signes et les publie."""
    import cv2

    from .modele import charger_modele

    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--modele", type=Path, required=True)
    p.add_argument("--video", default="0", help="fichier vidéo ou indice de webcam")
    p.add_argument("--zmq", default=None, help="reçoit les images de l'acquisition (PULL, bind), ex. tcp://127.0.0.1:5555 ; remplace --video")
    p.add_argument("--seuil", type=float, default=0.5, help="confiance minimale (MOT-04)")
    p.add_argument("--debug", default=None, help="adresse ZeroMQ PUB du flux de débogage (ex. tcp://127.0.0.1:5556)")
    p.add_argument("--backend", default=None, help="URL du backend (POST), ex. http://127.0.0.1:8000/api/recognitions")
    p.add_argument("--session", default="rejeu")
    args = p.parse_args(argv)
    configurer_journal("moteur")
    publieur = PublieurDebug(args.debug)
    try:
        modele, vocab, longueur, version = charger_modele(args.modele)
        reco = Reconnaisseur(modele, vocab, longueur, version, args.seuil)
        points = PointsMediaPipe()
        moteur = Moteur(points, reco, args.session, publieur)
        sortie = _Sortie(PublieurBackend(args.backend) if args.backend else None)
        flux = _flux_zmq(args.zmq) if args.zmq else _flux_video(args.video, cv2)
        try:
            for n, image, horodatage in flux:
                if (m := moteur.traiter_image(n, image, horodatage)) is not None:
                    sortie.emettre(m)
            if (m := moteur.terminer()) is not None:
                sortie.emettre(m)
        finally:
            flux.close()
            points.fermer()
    except MoteurError as e:
        log.error("%s", e)
        return 1
    finally:
        publieur.fermer()
    return 0


if __name__ == "__main__":
    sys.exit(main())
