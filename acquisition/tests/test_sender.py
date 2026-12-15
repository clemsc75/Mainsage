"""ACQ-07 (thread 4) : encodage JPEG et envoi ZeroMQ PUSH avec numéro et horodatage."""

import json

import cv2
import numpy as np
import pytest
import zmq

from acquisition.errors import SendError
from acquisition.sender import ZmqSender, encode_jpeg


def test_encode_jpeg_produit_un_jpeg_decodable():
    octets = encode_jpeg(np.full((48, 64, 3), 120, np.uint8), quality=80)
    assert octets[:2] == b"\xff\xd8"
    assert cv2.imdecode(np.frombuffer(octets, np.uint8), cv2.IMREAD_COLOR).shape == (48, 64, 3)


def test_qualite_hors_bornes_refusee():
    with pytest.raises(SendError):
        encode_jpeg(np.zeros((8, 8, 3), np.uint8), quality=0)


def test_zmq_sender_envoie_entete_json_puis_jpeg():
    ctx = zmq.Context()
    pull = ctx.socket(zmq.PULL)
    port = pull.bind_to_random_port("tcp://127.0.0.1")
    pull.setsockopt(zmq.RCVTIMEO, 3000)
    sender = ZmqSender(f"tcp://127.0.0.1:{port}", context=ctx)
    try:
        sender.send(np.full((48, 64, 3), 200, np.uint8), index=42, timestamp=1234.5)
        entete, jpeg = pull.recv_multipart()
        assert json.loads(entete) == {"frame": 42, "timestamp": 1234.5, "width": 64, "height": 48}
        assert jpeg[:2] == b"\xff\xd8"
    finally:
        sender.close()
        pull.close()
        ctx.term()


def test_zmq_sender_ne_bloque_pas_sans_destinataire():
    ctx = zmq.Context()
    sender = ZmqSender("tcp://127.0.0.1:1", context=ctx, send_timeout_ms=100)
    try:
        sender.send(np.zeros((8, 8, 3), np.uint8), index=0, timestamp=0.0)
        with pytest.raises(SendError):
            for i in range(1, 5000):
                sender.send(np.zeros((8, 8, 3), np.uint8), index=i, timestamp=0.0)
    finally:
        sender.close()
        ctx.term()
