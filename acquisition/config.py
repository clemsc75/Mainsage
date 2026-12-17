"""Réglages du bloc d'acquisition, lus dans l'environnement (fichier .env, jamais dans le code)."""

from dataclasses import dataclass, field, replace
from typing import Mapping
from urllib.parse import unquote, urlsplit

from .errors import ConfigError
from .pid import PidConfig


def _nombre(env: Mapping[str, str], nom: str, defaut: float) -> float:
    try:
        return float(env.get(nom, defaut))
    except ValueError as exc:
        raise ConfigError(f"{nom} doit être un nombre") from exc


@dataclass(frozen=True)
class Settings:
    """Réglages de l'acquisition, lus depuis les variables d'environnement ACQ_*."""
    source: str
    zmq_endpoint: str
    diff_threshold: float
    blur_threshold: float
    jpeg_quality: int
    detector: str
    reader: str
    smoothing_alpha: float
    hold_frames: int
    tilt_enabled: bool
    ptz_pulse: float
    ptz_settle: float
    search_pulses: int
    startup_grace: float
    lock_target: bool
    pid_pan: PidConfig
    pid_tilt: PidConfig
    onvif_host: str | None = None
    onvif_port: int = 8899
    onvif_user: str | None = None
    onvif_password: str | None = field(default=None, repr=False)

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "Settings":
        """Construit les réglages depuis un dictionnaire d'environnement ; lève ConfigError si ACQ_SOURCE manque ou si une valeur est invalide."""
        source = env.get("ACQ_SOURCE")
        if not source:
            raise ConfigError("ACQ_SOURCE est obligatoire (URL RTSP de MediaMTX ou chemin d'un fichier vidéo)")
        pid = PidConfig(
            kp=_nombre(env, "ACQ_PID_KP", 0.5), ki=_nombre(env, "ACQ_PID_KI", 0.0),
            kd=_nombre(env, "ACQ_PID_KD", 0.0), dead_zone=_nombre(env, "ACQ_PID_DEAD_ZONE", 0.2),
            output_limit=_nombre(env, "ACQ_PID_OUTPUT_LIMIT", 0.4),
            integral_limit=_nombre(env, "ACQ_PID_INTEGRAL_LIMIT", 0.5),
        )
        utilisateur, mot_de_passe = env.get("ACQ_ONVIF_USER"), env.get("ACQ_ONVIF_PASSWORD")
        if not (utilisateur and mot_de_passe) and env.get("CAMERA_RTSP_URL"):
            # Même compte local que le flux de la caméra, déjà dans le .env de l'outil du point d'accès.
            morceaux = urlsplit(env["CAMERA_RTSP_URL"])
            utilisateur = utilisateur or unquote(morceaux.username or "") or None
            mot_de_passe = mot_de_passe or unquote(morceaux.password or "") or None
        impulsion = _nombre(env, "ACQ_PTZ_PULSE", 0.3)
        if impulsion <= 0:
            raise ConfigError("ACQ_PTZ_PULSE doit être positive (durée d'une impulsion, en secondes)")
        grace = _nombre(env, "ACQ_STARTUP_GRACE", 3.0)
        if grace < 0:
            raise ConfigError("ACQ_STARTUP_GRACE doit être positive ou nulle (secondes sans mouvement au lancement)")
        lecteur = env.get("ACQ_READER", "ffmpeg")
        if lecteur not in ("ffmpeg", "opencv"):
            raise ConfigError(f"ACQ_READER doit valoir ffmpeg ou opencv : {lecteur}")
        detecteur = env.get("ACQ_DETECTOR", "pose")
        if detecteur not in ("pose", "hog"):
            raise ConfigError(f"ACQ_DETECTOR doit valoir pose ou hog : {detecteur}")
        return cls(
            source=source,
            zmq_endpoint=env.get("ACQ_ZMQ_ENDPOINT", "tcp://127.0.0.1:5555"),
            diff_threshold=_nombre(env, "ACQ_DIFF_THRESHOLD", 5.0),
            blur_threshold=_nombre(env, "ACQ_BLUR_THRESHOLD", 100.0),
            jpeg_quality=int(_nombre(env, "ACQ_JPEG_QUALITY", 85)),
            detector=detecteur,
            reader=lecteur,
            smoothing_alpha=_nombre(env, "ACQ_SMOOTHING_ALPHA", 0.5),
            hold_frames=int(_nombre(env, "ACQ_HOLD_FRAMES", 15)),
            ptz_pulse=impulsion,
            ptz_settle=_nombre(env, "ACQ_PTZ_SETTLE", 1.3),
            search_pulses=int(_nombre(env, "ACQ_SEARCH_PULSES", 3)),
            startup_grace=grace,
            lock_target=env.get("ACQ_LOCK_TARGET", "0") == "1",
            tilt_enabled=env.get("ACQ_TILT_ENABLED", "0") in ("1", "true", "oui"),
            pid_pan=pid, pid_tilt=replace(pid, dead_zone=_nombre(env, "ACQ_TILT_DEAD_ZONE", 0.3)),
            onvif_host=env.get("ACQ_ONVIF_HOST"),
            onvif_port=int(_nombre(env, "ACQ_ONVIF_PORT", 8899)),
            onvif_user=utilisateur,
            onvif_password=mot_de_passe,
        )
