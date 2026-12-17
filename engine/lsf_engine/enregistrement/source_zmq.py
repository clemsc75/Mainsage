"""Source de l'enregistreur : images du module acquisition (signeur déjà suivi et recadré), reçues en ZeroMQ.

L'acquisition fait un PUSH en `connect` ; l'enregistreur est le PULL et fait le `bind`.
"""
from __future__ import annotations

import json

import numpy as np
import zmq

from ..errors import AucuneImageError, EnregistrementError


def estimer_fps(horodatages: list[float]) -> float:
    """Estime la cadence à partir d'horodatages ; lève EnregistrementError s'il y en a trop peu."""
    if len(horodatages) < 2 or horodatages[-1] <= horodatages[0]:
        raise EnregistrementError("Trop peu d'images horodatées pour estimer la cadence.")
    return (len(horodatages) - 1) / (horodatages[-1] - horodatages[0])


class SourceZmq:
    """Source d'images qui reçoit les images JPEG de l'acquisition par ZeroMQ."""
    def __init__(self, endpoint: str, delai_ms: int = 5000, contexte: zmq.Context | None = None) -> None:
        self._ctx = contexte or zmq.Context.instance()
        self._socket = self._ctx.socket(zmq.PULL)
        self._socket.setsockopt(zmq.LINGER, 0)
        self._socket.setsockopt(zmq.RCVTIMEO, delai_ms)
        self._socket.setsockopt(zmq.RCVHWM, 4)  # on garde les images fraîches, pas de file qui s'accumule
        if endpoint.endswith(":*"):
            base = endpoint[:-2]
            port = self._socket.bind_to_random_port(base)
            self.adresse = f"{base}:{port}"
        else:
            self._socket.bind(endpoint)
            self.adresse = endpoint
        self.dernier_horodatage: float | None = None
        self.dernier_numero: int | None = None

    def lire(self) -> np.ndarray:
        """Attend et décode l'image suivante ; lève AucuneImageError au bout du délai."""
        import cv2

        try:
            entete, jpeg = self._socket.recv_multipart()
        except zmq.Again as e:
            raise AucuneImageError(
                "Aucune image reçue : le module acquisition tourne-t-il (ACQ_ZMQ_ENDPOINT) ?"
            ) from e
        except ValueError as e:
            raise EnregistrementError("Message de l'acquisition mal formé.") from e
        try:
            donnees = json.loads(entete)
            self.dernier_horodatage = float(donnees["timestamp"])
            self.dernier_numero = int(donnees["frame"])
        except (ValueError, KeyError, TypeError) as e:
            raise EnregistrementError(f"En-tête de l'acquisition invalide : {e}") from e
        image = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            raise EnregistrementError("Image JPEG de l'acquisition illisible.")
        return image

    def fermer(self) -> None:
        """Ferme la socket."""
        self._socket.close(0)
