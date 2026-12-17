"""ACQ-07 : chaîne de threads reliés par des files bornées.

T1 capture -> T2 autofocus -> T3 sélection -> T4 envoi, et T2 -> T5 correction PTZ.
Chaque file garde les images les plus récentes : quand un thread est en retard,
la plus ancienne est abandonnée, le retard ne s'accumule donc jamais.
"""

import logging
import queue
import threading
import time
from dataclasses import dataclass
from typing import Any

from .detector import PersonDetector
from .errors import SendError
from .framing import signer_crop
from .selection import FrameSelector
from .smoothing import BoxSmoother
from .sharpness import is_blurry
from .sources import CameraSource
from .tracking import PtzTracker

log = logging.getLogger(__name__)
_FIN = object()
_ATTENTE = 0.1


def put_latest(q: queue.Queue, item: Any) -> None:
    """Dépose sans jamais attendre ; si la file est pleine, abandonne l'élément le plus ancien."""
    while True:
        try:
            q.put_nowait(item)
            return
        except queue.Full:
            try:
                q.get_nowait()
            except queue.Empty:
                pass


@dataclass
class Stats:
    """Compteurs du pipeline : images capturées, floues, retenues, envoyées et en échec d'envoi."""
    captured: int = 0
    blurry: int = 0
    selected: int = 0
    sent: int = 0
    send_failed: int = 0


class Pipeline:
    """Chaîne d'acquisition en 5 threads : capture, détection, suivi PTZ, sélection et envoi au moteur."""
    def __init__(self, source: CameraSource, detector: PersonDetector, selector: FrameSelector,
                 sender, tracker: PtzTracker, queue_size: int = 2, blur_threshold: float = 100.0,
                 smoother: BoxSmoother | None = None):
        self.source, self.detector, self.selector = source, detector, selector
        self.sender, self.tracker = sender, tracker
        self.blur_threshold, self.smoother = blur_threshold, smoother
        self.stats = Stats()
        self._q_capture = queue.Queue(queue_size)
        self._q_cadre = queue.Queue(queue_size)
        self._q_retenue = queue.Queue(queue_size)
        self._q_ptz = queue.Queue(1)
        self._stop = threading.Event()
        self._erreur: BaseException | None = None
        self._threads = [
            threading.Thread(target=self._proteger(f), name=nom, daemon=True)
            for nom, f in (("capture", self._capture), ("autofocus", self._autofocus),
                           ("selection", self._selection), ("envoi", self._envoi),
                           ("ptz", self._ptz))
        ]

    def _proteger(self, travail):
        def lancer():
            try:
                travail()
            except Exception as exc:  # noqa: BLE001 - remontée au thread principal
                log.exception("erreur dans le thread %s", threading.current_thread().name)
                if self._erreur is None:
                    self._erreur = exc
                self._stop.set()
        return lancer

    def _prendre(self, q: queue.Queue):
        while not self._stop.is_set():
            try:
                return q.get(timeout=_ATTENTE)
            except queue.Empty:
                continue
        return _FIN

    def _capture(self) -> None:
        try:
            while not self._stop.is_set():
                frame = self.source.read()
                if frame is None:
                    if self.source.live:
                        continue
                    break
                self.stats.captured += 1
                put_latest(self._q_capture, frame)
        finally:
            put_latest(self._q_capture, _FIN)

    def _autofocus(self) -> None:
        try:
            while (frame := self._prendre(self._q_capture)) is not _FIN:
                image = frame.image
                if is_blurry(image, self.blur_threshold):
                    self.stats.blurry += 1
                h, w = image.shape[:2]
                boite = self.detector.detect(image)
                if self.smoother is not None:
                    boite = self.smoother.update(boite)
                if boite is not None and not boite.tete_hors_champ:
                    c = signer_crop(boite, w, h)
                    image = image[c.y:c.y + c.h, c.x:c.x + c.w]
                put_latest(self._q_cadre, (frame, image))
                put_latest(self._q_ptz, (boite, w, h))
        finally:
            put_latest(self._q_cadre, _FIN)
            put_latest(self._q_ptz, _FIN)

    def _selection(self) -> None:
        try:
            while (item := self._prendre(self._q_cadre)) is not _FIN:
                frame, image = item
                if self.selector.offer(image):
                    self.stats.selected += 1
                    put_latest(self._q_retenue, (frame, image))
        finally:
            put_latest(self._q_retenue, _FIN)

    def _envoi(self) -> None:
        while (item := self._prendre(self._q_retenue)) is not _FIN:
            frame, image = item
            try:
                self.sender.send(image, frame.index, frame.timestamp)
                self.stats.sent += 1
            except SendError as exc:
                self.stats.send_failed += 1
                log.warning("image %d abandonnée : %s", frame.index, exc)

    def _ptz(self) -> None:
        precedent = time.monotonic()
        try:
            while (item := self._prendre(self._q_ptz)) is not _FIN:
                boite, w, h = item
                maintenant = time.monotonic()
                self.tracker.track(boite, w, h, dt=max(maintenant - precedent, 1e-3))
                precedent = maintenant
        finally:
            self.tracker.halt()

    def start(self) -> None:
        """Démarre les threads du pipeline."""
        for t in self._threads:
            t.start()

    def stop(self, timeout: float = 5.0) -> None:
        """Arrête les threads, ferme la source et attend leur fin (timeout en secondes)."""
        self._stop.set()
        self.source.close()  # débloque une lecture en attente (ffmpeg)
        for t in self._threads:
            t.join(timeout)

    def run_until_exhausted(self, timeout: float | None = 60.0) -> None:
        """Lance la chaîne et attend la fin du flux (source finie) ; remonte la première erreur."""
        self.start()
        limite = None if timeout is None else time.monotonic() + timeout
        for t in self._threads:
            t.join(None if limite is None else max(limite - time.monotonic(), 0))
        if any(t.is_alive() for t in self._threads):
            self.stop()
            raise TimeoutError("la chaîne d'acquisition n'a pas fini dans le délai")
        if self._erreur is not None:
            raise self._erreur
