"""ACQ-01 : sources vidéo (fichier, flux RTSP avec reconnexion automatique)."""

import logging
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit

import cv2
import numpy as np

from .errors import SourceError

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Frame:
    image: np.ndarray
    index: int
    timestamp: float  # secondes, horloge monotone


class CameraSource(ABC):
    supports_ptz: bool
    live: bool  # True : un None est une coupure passagère ; False : fin du flux

    @abstractmethod
    def read(self) -> Frame | None: ...

    @abstractmethod
    def close(self) -> None: ...


class FileSource(CameraSource):
    supports_ptz = False  # avec un fichier, la correction pan/tilt est désactivée
    live = False

    def __init__(self, path: str | Path):
        self._cap = cv2.VideoCapture(str(path))
        if not Path(path).is_file() or not self._cap.isOpened():
            raise SourceError(f"fichier vidéo illisible : {path}")
        self._index = 0

    def read(self) -> Frame | None:
        ok, image = self._cap.read()
        if not ok:
            return None
        frame = Frame(image, self._index, self._cap.get(cv2.CAP_PROP_POS_MSEC) / 1000.0)
        self._index += 1
        return frame

    def close(self) -> None:
        self._cap.release()


def _ouvrir_rtsp(url: str):
    return cv2.VideoCapture(url, cv2.CAP_FFMPEG)


class RtspSource(CameraSource):
    supports_ptz = True
    live = True

    def __init__(self, url: str, capture_factory: Callable = _ouvrir_rtsp,
                 sleep: Callable[[float], None] = time.sleep, reconnect_delay: float = 1.0):
        self._url = url
        self._factory = capture_factory
        self._sleep = sleep
        self._delai = reconnect_delay
        self._cap = None
        self._index = 0

    def __repr__(self) -> str:
        p = urlsplit(self._url)  # sans identifiants
        return f"RtspSource({p.scheme}://{p.hostname}:{p.port}{p.path})"

    def read(self) -> Frame | None:
        if self._cap is None:
            self._cap = self._factory(self._url)
            if not self._cap.isOpened():
                return self._coupure("ouverture du flux impossible")
        ok, image = self._cap.read()
        if not ok:
            return self._coupure("flux interrompu")
        frame = Frame(image, self._index, time.monotonic())
        self._index += 1
        return frame

    def _coupure(self, raison: str) -> None:
        log.warning("%s : reconnexion dans %.1f s (%r)", raison, self._delai, self)
        if self._cap is not None:
            self._cap.release()
            self._cap = None
        self._sleep(self._delai)
        return None

    def close(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None
