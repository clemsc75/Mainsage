"""ACQ-01 : sources vidéo (fichier, flux RTSP avec reconnexion automatique)."""

import logging
import subprocess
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
    """Image capturée avec son numéro et son horodatage en secondes (horloge monotone)."""
    image: np.ndarray
    index: int
    timestamp: float  # secondes, horloge monotone


class CameraSource(ABC):
    """Interface d'une source vidéo (caméra RTSP ou fichier)."""
    supports_ptz: bool
    live: bool  # True : un None est une coupure passagère ; False : fin du flux

    @abstractmethod
    def read(self) -> Frame | None: ...

    @abstractmethod
    def close(self) -> None: ...


class FileSource(CameraSource):
    """Source vidéo lue depuis un fichier, sans correction PTZ."""
    supports_ptz = False  # avec un fichier, la correction pan/tilt est désactivée
    live = False

    def __init__(self, path: str | Path):
        self._cap = cv2.VideoCapture(str(path))
        if not Path(path).is_file() or not self._cap.isOpened():
            raise SourceError(f"fichier vidéo illisible : {path}")
        self._index = 0

    def read(self) -> Frame | None:
        """Lit l'image suivante du fichier ; None à la fin."""
        ok, image = self._cap.read()
        if not ok:
            return None
        frame = Frame(image, self._index, self._cap.get(cv2.CAP_PROP_POS_MSEC) / 1000.0)
        self._index += 1
        return frame

    def close(self) -> None:
        """Ferme le fichier."""
        self._cap.release()


def _ouvrir_rtsp(url: str):
    return cv2.VideoCapture(url, cv2.CAP_FFMPEG)


class RtspSource(CameraSource):
    """Source caméra RTSP via OpenCV, avec reconnexion automatique après une coupure."""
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
        """Lit l'image suivante ; ouvre ou rouvre le flux au besoin et renvoie None en cas de coupure."""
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
        """Ferme le flux RTSP."""
        if self._cap is not None:
            self._cap.release()
            self._cap = None


def _sonder_taille(url: str) -> tuple[int, int]:
    """Largeur et hauteur du flux vidéo, par ffprobe."""
    try:
        sortie = subprocess.run(
            ["ffprobe", "-v", "error", "-rtsp_transport", "tcp", "-select_streams", "v:0",
             "-show_entries", "stream=width,height", "-of", "csv=p=0", url],
            capture_output=True, text=True, timeout=15, check=True).stdout.strip()
        largeur, hauteur = (int(v) for v in sortie.split(",")[:2])
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        raise SourceError("taille du flux illisible (ffprobe installé ? flux en ligne ?)") from exc
    return largeur, hauteur


def _lancer_ffmpeg(commande: list[str]):
    return subprocess.Popen(commande, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)


class FfmpegRtspSource(CameraSource):
    """RTSP lu par ffmpeg à faible latence : ~0,7 s de moins que OpenCV (mesuré le 2026-12-11)."""

    supports_ptz = True
    live = True

    def __init__(self, url: str, probe: Callable = _sonder_taille, launcher: Callable = _lancer_ffmpeg,
                 sleep: Callable[[float], None] = time.sleep, reconnect_delay: float = 1.0):
        self._url, self._probe, self._launcher = url, probe, launcher
        self._sleep, self._delai = sleep, reconnect_delay
        self._taille: tuple[int, int] | None = None
        self._processus = None
        self._index = 0

    def __repr__(self) -> str:
        p = urlsplit(self._url)  # sans identifiants
        return f"FfmpegRtspSource({p.scheme}://{p.hostname}:{p.port}{p.path})"

    def _commande(self) -> list[str]:
        return ["ffmpeg", "-loglevel", "error", "-fflags", "nobuffer", "-flags", "low_delay",
                "-probesize", "32", "-analyzeduration", "0", "-rtsp_transport", "tcp", "-i", self._url,
                "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]

    def read(self) -> Frame | None:
        """Lit l'image suivante en décodant le flux RTSP avec un processus ffmpeg ; None en cas de coupure."""
        if self._taille is None:
            self._taille = self._probe(self._url)
        largeur, hauteur = self._taille
        if self._processus is None:
            self._processus = self._launcher(self._commande())
        octets = self._processus.stdout.read(largeur * hauteur * 3)
        if len(octets) < largeur * hauteur * 3:
            return self._coupure()
        image = np.frombuffer(octets, np.uint8).reshape(hauteur, largeur, 3)
        frame = Frame(image, self._index, time.monotonic())
        self._index += 1
        return frame

    def _coupure(self) -> None:
        log.warning("flux interrompu : reconnexion dans %.1f s (%r)", self._delai, self)
        self.close()
        self._sleep(self._delai)
        return None

    def close(self) -> None:
        """Arrête le processus ffmpeg."""
        if self._processus is not None:
            self._processus.kill()
            try:
                self._processus.wait(timeout=2)
            except (subprocess.TimeoutExpired, OSError):
                pass
            self._processus = None
