"""MOT-06 : flux de débogage ZeroMQ PUB (désactivé par défaut), squelette, pause et pas à pas."""
import time

import numpy as np
import pytest

zmq = pytest.importorskip("zmq")

from lsf_engine.debug.lecture import ControleLecture  # noqa: E402
from lsf_engine.debug.publieur import PublieurDebug, TrameDebug, decoder  # noqa: E402
from lsf_engine.debug.squelette import segments_squelette  # noqa: E402
from lsf_engine.keypoints import DIM_IMAGE  # noqa: E402


def trame(n):
    return TrameDebug(numero=n, image=np.zeros((48, 64, 3), np.uint8), points=np.zeros(DIM_IMAGE, np.float32),
                      en_geste=False, probas=None)


def test_publieur_desactive_ne_fait_rien():
    p = PublieurDebug(None)
    assert not p.actif
    p.publier(trame(0))  # ne lève pas, n'ouvre aucun port
    p.fermer()


def test_aller_retour_sur_zeromq():
    adresse = "tcp://127.0.0.1:55731"
    pub = PublieurDebug(adresse)
    ctx = zmq.Context.instance()
    sub = ctx.socket(zmq.SUB)
    sub.setsockopt(zmq.SUBSCRIBE, b"")
    sub.connect(adresse)
    t = trame(7)
    t.points[5] = 0.5
    t.probas = [("bonjour", 0.7), ("merci", 0.2)]
    recu = None
    fin = time.time() + 3
    while recu is None and time.time() < fin:
        pub.publier(t)
        if sub.poll(100):
            recu = decoder(sub.recv_multipart())
    pub.fermer(), sub.close()
    assert recu is not None
    assert recu.numero == 7 and recu.image.shape == (48, 64, 3)
    assert recu.points[5] == pytest.approx(0.5) and recu.probas == [("bonjour", 0.7), ("merci", 0.2)]


def test_squelette_ignore_les_points_absents():
    assert segments_squelette(np.zeros(DIM_IMAGE, np.float32), 640, 480) == []


def test_squelette_trace_un_bras():
    v = np.zeros(DIM_IMAGE, np.float32)
    for i, (x, y) in {11: (0.6, 0.3), 13: (0.7, 0.5)}.items():  # épaule gauche, coude gauche
        v[i * 4 : i * 4 + 4] = (x, y, 0.0, 1.0)
    (seg,) = segments_squelette(v, 100, 200)
    assert sorted(seg) == [(60, 60), (70, 100)]


def test_pause_fige_l_affichage_et_pas_a_pas_avance():
    c = ControleLecture()
    for n in range(5):
        c.ajouter(trame(n))
    assert c.courante().numero == 4  # en lecture : la plus récente
    c.pause()
    c.ajouter(trame(5))
    assert c.courante().numero == 4  # figée pendant la pause
    assert c.pas().numero == 5
    c.reprendre()
    assert c.courante().numero == 5


def test_pas_en_arriere():
    c = ControleLecture()
    for n in range(3):
        c.ajouter(trame(n))
    c.pause()
    assert c.pas(-1).numero == 1
