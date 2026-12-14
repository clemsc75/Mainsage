"""Source de l'enregistreur : images recadrées envoyées par le module acquisition (ZeroMQ PUSH)."""
import json

import cv2
import numpy as np
import pytest
import zmq

from lsf_engine.enregistrement.source_zmq import SourceZmq, estimer_fps
from lsf_engine.errors import EnregistrementError


def envoyer(push, image, index, ts):
    ok, jpg = cv2.imencode(".jpg", image)
    entete = json.dumps({"frame": index, "timestamp": ts, "width": image.shape[1], "height": image.shape[0]})
    push.send_multipart([entete.encode(), jpg.tobytes()])


@pytest.fixture
def paire():
    ctx = zmq.Context()
    src = SourceZmq("tcp://127.0.0.1:*", delai_ms=500, contexte=ctx)
    push = ctx.socket(zmq.PUSH)
    push.connect(src.adresse)
    yield src, push
    push.close(0)
    src.fermer()
    ctx.term()


def test_recoit_une_image_et_son_horodatage(paire):
    src, push = paire
    envoyer(push, np.full((64, 36, 3), 90, np.uint8), 7, 1234.5)
    image = src.lire()
    assert image.shape == (64, 36, 3)
    assert src.dernier_horodatage == 1234.5
    assert src.dernier_numero == 7


def test_delai_depasse_est_une_erreur_explicite(paire):
    src, _ = paire
    with pytest.raises(EnregistrementError, match="acquisition"):
        src.lire()


def test_message_invalide_est_une_erreur(paire):
    src, push = paire
    push.send_multipart([b"pas du json", b"x"])
    with pytest.raises(EnregistrementError):
        src.lire()


def test_estimer_fps():
    assert estimer_fps([0.0, 0.1, 0.2, 0.3]) == pytest.approx(10.0)


def test_estimer_fps_avec_trop_peu_d_images():
    with pytest.raises(EnregistrementError):
        estimer_fps([1.0])


def test_delai_depasse_leve_une_erreur_distincte_des_autres(paire):
    from lsf_engine.errors import AucuneImageError

    src, _ = paire
    with pytest.raises(AucuneImageError):
        src.lire()
