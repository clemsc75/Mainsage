"""ACQ-07 (thread 4) : encodage JPEG et envoi au moteur par ZeroMQ PUSH."""

import json

import cv2
import numpy as np
import zmq

from .errors import SendError


def encode_jpeg(image: np.ndarray, quality: int = 85) -> bytes:
    """Encode une image en JPEG (qualité de 1 à 100) ; lève SendError si l'encodage échoue."""
    if not 1 <= quality <= 100:
        raise SendError(f"qualité JPEG hors de 1 à 100 : {quality}")
    ok, tampon = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise SendError("encodage JPEG impossible")
    return tampon.tobytes()


class ZmqSender:
    """Message en deux parties : en-tête JSON (numéro, horodatage, taille) puis JPEG."""

    def __init__(self, endpoint: str, context: zmq.Context | None = None,
                 quality: int = 85, send_timeout_ms: int = 200, hwm: int = 4):
        self._ctx = context or zmq.Context.instance()
        self._quality = quality
        self._socket = self._ctx.socket(zmq.PUSH)
        self._socket.setsockopt(zmq.LINGER, 0)
        self._socket.setsockopt(zmq.SNDHWM, hwm)
        self._socket.setsockopt(zmq.SNDTIMEO, send_timeout_ms)
        self._socket.connect(endpoint)

    def send(self, image: np.ndarray, index: int, timestamp: float) -> None:
        """Envoie l'en-tête JSON (index, horodatage, taille) puis l'image JPEG en ZeroMQ ; lève SendError si le moteur est injoignable."""
        h, w = image.shape[:2]
        entete = json.dumps({"frame": index, "timestamp": timestamp, "width": w, "height": h})
        try:
            self._socket.send_multipart([entete.encode(), encode_jpeg(image, self._quality)])
        except zmq.Again as exc:
            raise SendError("moteur injoignable ou saturé") from exc

    def close(self) -> None:
        """Ferme la socket ZeroMQ."""
        self._socket.close()
