"""Réglages du bloc d'acquisition, lus dans l'environnement (fichier .env, jamais dans le code)."""

from dataclasses import dataclass, replace
from typing import Mapping

from .errors import ConfigError
from .pid import PidConfig


def _nombre(env: Mapping[str, str], nom: str, defaut: float) -> float:
    try:
        return float(env.get(nom, defaut))
    except ValueError as exc:
        raise ConfigError(f"{nom} doit être un nombre") from exc


@dataclass(frozen=True)
class Settings:
    source: str
    zmq_endpoint: str
    diff_threshold: float
    blur_threshold: float
    jpeg_quality: int
    pid_pan: PidConfig
    pid_tilt: PidConfig
    onvif_host: str | None = None
    onvif_port: int = 8899
    onvif_user: str | None = None
    onvif_password: str | None = None

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "Settings":
        source = env.get("ACQ_SOURCE")
        if not source:
            raise ConfigError("ACQ_SOURCE est obligatoire (URL RTSP de MediaMTX ou chemin d'un fichier vidéo)")
        pid = PidConfig(
            kp=_nombre(env, "ACQ_PID_KP", 0.6), ki=_nombre(env, "ACQ_PID_KI", 0.05),
            kd=_nombre(env, "ACQ_PID_KD", 0.1), dead_zone=_nombre(env, "ACQ_PID_DEAD_ZONE", 0.08),
            output_limit=_nombre(env, "ACQ_PID_OUTPUT_LIMIT", 0.5),
            integral_limit=_nombre(env, "ACQ_PID_INTEGRAL_LIMIT", 0.5),
        )
        return cls(
            source=source,
            zmq_endpoint=env.get("ACQ_ZMQ_ENDPOINT", "tcp://127.0.0.1:5555"),
            diff_threshold=_nombre(env, "ACQ_DIFF_THRESHOLD", 5.0),
            blur_threshold=_nombre(env, "ACQ_BLUR_THRESHOLD", 100.0),
            jpeg_quality=int(_nombre(env, "ACQ_JPEG_QUALITY", 85)),
            pid_pan=pid, pid_tilt=replace(pid),
            onvif_host=env.get("ACQ_ONVIF_HOST"),
            onvif_port=int(_nombre(env, "ACQ_ONVIF_PORT", 8899)),
            onvif_user=env.get("ACQ_ONVIF_USER"),
            onvif_password=env.get("ACQ_ONVIF_PASSWORD"),
        )
