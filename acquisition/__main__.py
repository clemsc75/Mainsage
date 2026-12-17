"""Lance le bloc d'acquisition : python -m acquisition (variables ACQ_* dans l'environnement)."""

import logging
import os
import signal
import sys
import threading

from .config import Settings
from .detector import HogPersonDetector, PoseDetector
from .errors import AcquisitionError, PtzError
from .pipeline import Pipeline
from .ptz import FakePtzController
from .selection import FrameSelector
from .smoothing import BoxSmoother
from .sender import ZmqSender
from .sources import FfmpegRtspSource, FileSource, RtspSource
from .tracking import PtzTracker

try:
    from mainsage_logs import configurer
except ImportError:  # module partagé absent (image réduite) : logs sur la console seulement
    def configurer(source, **_):
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

log = logging.getLogger("acquisition")


def _source(reglages: Settings):
    if reglages.source.startswith("rtsp://"):
        return FfmpegRtspSource(reglages.source) if reglages.reader == "ffmpeg" else RtspSource(reglages.source)
    return FileSource(reglages.source)


def _ptz(reglages: Settings, source):
    """Avec un fichier, ou sans ONVIF configuré, la correction pan/tilt est désactivée."""
    if not source.supports_ptz or not reglages.onvif_host:
        return FakePtzController(), False
    from .onvif_ptz import connecter
    try:
        return connecter(reglages.onvif_host, reglages.onvif_port,
                         reglages.onvif_user or "", reglages.onvif_password or ""), True
    except PtzError as exc:
        log.warning("ONVIF indisponible, l'acquisition continue sans pan/tilt : %s", exc)
        return FakePtzController(), False


def main(argv=None, env=None) -> int:
    """Point d'entrée : lit les réglages (variables ACQ_*), assemble source, détecteur, PTZ et envoi, puis lance le pipeline. Renvoie le code de sortie."""
    configurer("acquisition")
    try:
        reglages = Settings.from_env(os.environ if env is None else env)
        source = _source(reglages)
        ptz, actif = _ptz(reglages, source)
        detecteur = PoseDetector(verrouiller_cible=reglages.lock_target) if reglages.detector == "pose" else HogPersonDetector()
        pipeline = Pipeline(
            source=source, detector=detecteur,
            selector=FrameSelector(reglages.diff_threshold),
            sender=ZmqSender(reglages.zmq_endpoint, quality=reglages.jpeg_quality),
            tracker=PtzTracker(ptz, reglages.pid_pan, reglages.pid_tilt, enabled=actif, tilt_enabled=reglages.tilt_enabled,
                               pulse_s=reglages.ptz_pulse, settle_s=reglages.ptz_settle, search_pulses=reglages.search_pulses,
                               startup_grace_s=reglages.startup_grace),
            blur_threshold=reglages.blur_threshold,
            smoother=BoxSmoother(reglages.smoothing_alpha, reglages.hold_frames),
        )
        if threading.current_thread() is threading.main_thread():
            signal.signal(signal.SIGINT, lambda *_: pipeline.stop())
        try:
            pipeline.run_until_exhausted(timeout=None)
        finally:
            source.close()
            detecteur.close()
    except AcquisitionError as exc:
        log.error("%s", exc)
        return 2
    log.info("fin du flux : %s", pipeline.stats)
    return 0


if __name__ == "__main__":
    sys.exit(main())
