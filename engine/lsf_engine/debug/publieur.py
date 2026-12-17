"""Flux de débogage ZeroMQ PUB (MOT-06). Désactivé par défaut : `PublieurDebug(None)` ne fait rien.

Trame = [JSON (numéro, geste, probabilités, points), JPEG de l'image].
"""
from __future__ import annotations

import json
from dataclasses import dataclass

import numpy as np

from ..errors import EnregistrementError


@dataclass
class TrameDebug:
    """Trame de débogage : image, points clés bruts, état du geste et probabilités."""
    numero: int
    image: np.ndarray  # BGR
    points: np.ndarray  # (1662,) brut
    en_geste: bool
    probas: list[tuple[str, float]] | None


class PublieurDebug:
    """Publie les trames de débogage en ZeroMQ ; inactif si aucune adresse n'est donnée."""
    def __init__(self, adresse: str | None) -> None:
        self._socket = None
        if adresse is None:
            return
        import zmq

        self._socket = zmq.Context.instance().socket(zmq.PUB)
        self._socket.setsockopt(zmq.LINGER, 0)
        self._socket.setsockopt(zmq.SNDHWM, 20)  # le débogage ne doit jamais ralentir le moteur
        self._socket.bind(adresse)

    @property
    def actif(self) -> bool:
        """Vrai si le publieur envoie réellement des trames."""
        return self._socket is not None

    def publier(self, t: TrameDebug) -> None:
        """Envoie une trame (métadonnées JSON et image JPEG) ; sans effet si inactif."""
        if self._socket is None:
            return
        import cv2

        ok, jpeg = cv2.imencode(".jpg", t.image, [cv2.IMWRITE_JPEG_QUALITY, 80])
        if not ok:
            raise EnregistrementError("Encodage JPEG du flux de débogage impossible.")
        meta = {
            "numero": t.numero,
            "en_geste": t.en_geste,
            "probas": t.probas,
            "points": t.points.tolist(),
        }
        self._socket.send_multipart([json.dumps(meta).encode(), jpeg.tobytes()])

    def fermer(self) -> None:
        """Ferme la socket."""
        if self._socket is not None:
            self._socket.close()
            self._socket = None


def decoder(parties: list[bytes]) -> TrameDebug:
    """Reconstruit une TrameDebug depuis les deux parties reçues (métadonnées JSON, image JPEG)."""
    import cv2

    meta = json.loads(parties[0])
    image = cv2.imdecode(np.frombuffer(parties[1], np.uint8), cv2.IMREAD_COLOR)
    probas = [(label, p) for label, p in meta["probas"]] if meta["probas"] else None
    return TrameDebug(meta["numero"], image, np.array(meta["points"], np.float32), meta["en_geste"], probas)
