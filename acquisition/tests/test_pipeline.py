"""ACQ-07 : chaîne de threads reliés par des files bornées."""

import queue
import threading
import time

import numpy as np
import pytest

from acquisition.detector import FakePersonDetector
from acquisition.framing import Box
from acquisition.pid import PidConfig
from acquisition.pipeline import Pipeline, put_latest
from acquisition.ptz import FakePtzController
from acquisition.selection import FrameSelector
from acquisition.sources import Frame
from acquisition.tracking import PtzTracker

PID = PidConfig(kp=1.0, ki=0.0, kd=0.0, dead_zone=0.05, output_limit=1.0, integral_limit=1.0)


class SourceSynthetique:
    """N images : la luminosité change à chaque image, puis fin de flux."""

    supports_ptz = True
    live = False

    def __init__(self, n, pause=0.0):
        self._n, self._i, self._pause = n, 0, pause

    def read(self):
        if self._i >= self._n:
            return None
        time.sleep(self._pause)
        image = np.full((108, 192, 3), (self._i * 50) % 256, np.uint8)
        frame = Frame(image=image, index=self._i, timestamp=float(self._i))
        self._i += 1
        return frame

    def close(self):
        pass


class EnvoiNote:
    def __init__(self, delai=0.0):
        self.envoyes, self._delai = [], delai

    def send(self, image, index, timestamp):
        time.sleep(self._delai)
        self.envoyes.append(index)

    def close(self):
        pass


def _pipeline(source, envoi, seuil=5.0, detecteur=None, ptz=None):
    ptz = ptz or FakePtzController()
    return Pipeline(
        source=source,
        detector=detecteur or FakePersonDetector([Box(120, 20, 40, 60)] * 1000),
        selector=FrameSelector(threshold_percent=seuil),
        sender=envoi,
        tracker=PtzTracker(ptz, pan=PID, tilt=PID),
        queue_size=2,
    ), ptz


def test_put_latest_garde_la_derniere_image():
    q = queue.Queue(maxsize=1)
    for i in range(5):
        put_latest(q, i)
    assert q.get_nowait() == 4


def test_les_images_differentes_traversent_toute_la_chaine():
    envoi = EnvoiNote()
    pipe, _ = _pipeline(SourceSynthetique(6), envoi)
    pipe.run_until_exhausted(timeout=5)
    assert envoi.envoyes == sorted(envoi.envoyes) and len(envoi.envoyes) >= 1


def test_seuil_eleve_ne_transmet_que_la_premiere_image():
    envoi = EnvoiNote()
    pipe, _ = _pipeline(SourceSynthetique(6), envoi, seuil=100.0)
    pipe.run_until_exhausted(timeout=5)
    assert len(envoi.envoyes) == 1


def test_le_thread_ptz_recoit_la_position_du_signeur():
    pipe, ptz = _pipeline(SourceSynthetique(6, pause=0.01), EnvoiNote())
    pipe.run_until_exhausted(timeout=5)
    assert ptz.commands, "au moins une commande pan/tilt attendue"
    assert all(pan > 0 for pan, _ in ptz.commands)  # signeur à droite du centre


def test_envoi_lent_ne_ralentit_pas_la_capture_et_le_retard_ne_s_accumule_pas():
    envoi = EnvoiNote(delai=0.05)
    pipe, _ = _pipeline(SourceSynthetique(100), envoi, seuil=0.0)
    debut = time.monotonic()
    pipe.run_until_exhausted(timeout=10)
    assert time.monotonic() - debut < 3.0          # 100 x 0,05 s = 5 s si la chaîne bloquait
    assert len(envoi.envoyes) < 100                # des images ont été abandonnées
    assert pipe.stats.captured == 100


def test_arret_propre_des_threads():
    pipe, _ = _pipeline(SourceSynthetique(10_000, pause=0.001), EnvoiNote())
    avant = threading.active_count()
    pipe.start()
    time.sleep(0.1)
    pipe.stop(timeout=3)
    assert threading.active_count() == avant


def test_une_erreur_dans_un_thread_arrete_la_chaine_et_est_remontee():
    class Detecteur:
        def detect(self, image):
            raise RuntimeError("boum")

    pipe, _ = _pipeline(SourceSynthetique(50, pause=0.01), EnvoiNote(), detecteur=Detecteur())
    with pytest.raises(RuntimeError, match="boum"):
        pipe.run_until_exhausted(timeout=5)


def test_un_envoi_en_echec_abandonne_l_image_sans_arreter_la_chaine():
    from acquisition.errors import SendError

    class EnvoiCasse(EnvoiNote):
        def send(self, image, index, timestamp):
            raise SendError("moteur absent")

    pipe, _ = _pipeline(SourceSynthetique(10, pause=0.005), EnvoiCasse(), seuil=0.0)
    pipe.run_until_exhausted(timeout=5)
    assert pipe.stats.send_failed >= 1


def test_le_lisseur_maintient_la_boite_pendant_un_trou_de_detection():
    from acquisition.smoothing import BoxSmoother

    boites = [Box(120, 20, 40, 60)] + [None] * 5
    ptz = FakePtzController()
    pipe = Pipeline(
        source=SourceSynthetique(6, pause=0.02), detector=FakePersonDetector(boites),
        selector=FrameSelector(threshold_percent=5.0), sender=EnvoiNote(),
        tracker=PtzTracker(ptz, pan=PID, tilt=PID, pulse_s=None), smoother=BoxSmoother(alpha=1.0, hold_frames=10),
        queue_size=2,
    )
    pipe.run_until_exhausted(timeout=5)
    assert len(ptz.commands) >= 3  # sans maintien, la caméra recevrait un arrêt après la 1re image


def test_tete_hors_champ_envoie_l_image_entiere_et_monte_la_camera():
    """On ne recadre pas sur des jambes : le moteur recevrait un bas de corps sans tête."""
    class Capture(EnvoiNote):
        def send(self, image, index, timestamp):
            self.forme = image.shape[:2]
            super().send(image, index, timestamp)

    envoi, ptz = Capture(), FakePtzController()
    pipe = Pipeline(
        source=SourceSynthetique(3), detector=FakePersonDetector([Box(80, 40, 40, 60, tete_hors_champ=True)] * 3),
        selector=FrameSelector(threshold_percent=5.0), sender=envoi,
        tracker=PtzTracker(ptz, pan=PID, tilt=PID, pulse_s=None), queue_size=2,
    )
    pipe.run_until_exhausted(timeout=5)
    assert envoi.forme == (108, 192)
    assert any(tilt > 0 for _, tilt in ptz.commands)
