"""Logique métier : traduit un message moteur en traduction stockée, et tient l'état d'exécution."""
from datetime import datetime, timedelta, timezone
from typing import Callable

from .camera import MediaMtxProbe
from .config import Config
from .repository import Repository
from .schemas import (NON_RECONNU, Candidate, Heartbeat, RecognitionIn, Settings, Source, Status,
                      Translation)


def utc_now() -> datetime:
    """Date et heure courantes en UTC."""
    return datetime.now(timezone.utc)


def as_utc(value: datetime) -> datetime:
    """Convertit une date en UTC (une date sans fuseau est supposée en UTC)."""
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


class Service:
    """Logique métier du backend : réglages, état du système et traitement des reconnaissances."""
    def __init__(self, config: Config, repo: Repository, clock: Callable[[], datetime] = utc_now,
                 camera_probe: Callable[[], bool] | None = None):
        self.config, self.repo, self.clock = config, repo, clock
        self.camera_probe = camera_probe or MediaMtxProbe(config.mediamtx_api, config.camera_path)
        self.settings = repo.load_settings()
        self.source = Source()
        self.upload_path = None  # fichier choisi comme source, lu par l'acquisition
        self._last_signal: datetime | None = None
        self._latency_ms = 0
        self._fps = 0.0

    # --- réglages -----------------------------------------------------------------------------
    def update_settings(self, settings: Settings) -> Settings:
        """Enregistre les nouveaux réglages."""
        self.settings = self.repo.save_settings(settings)
        return self.settings

    # --- moteur -------------------------------------------------------------------------------
    def heartbeat(self, beat: Heartbeat) -> None:
        """Enregistre un signal de vie du moteur (et sa cadence)."""
        self._last_signal = self.clock()
        if beat.fps_after_selection is not None:
            self._fps = beat.fps_after_selection

    def record(self, data: RecognitionIn) -> Translation:
        """BCK-01/02 : applique le seuil de confiance, horodate à la réception et stocke."""
        received = self.clock()
        top, alternatives = data.top, list(data.alternatives)
        recognized = top.label != NON_RECONNU and top.p >= self.settings.confidence_threshold
        if top.label != NON_RECONNU and not recognized:
            # Même présentation que le moteur sous son seuil (MOT-04) : le mot reste en candidat.
            alternatives.insert(0, top)
            top = Candidate(label=NON_RECONNU, p=top.p)
        timestamp = as_utc(data.timestamp)
        frame_ts = as_utc(data.frame_timestamp) if data.frame_timestamp else timestamp
        tr = self.repo.add_recognition(
            session_id=data.session_id, timestamp=timestamp, received_at=received, frame_timestamp=frame_ts,
            start_frame=data.start_frame, end_frame=data.end_frame, top=top, alternatives=alternatives,
            recognized=recognized, mode=self.settings.mode, model_version=data.model_version)
        self._last_signal = received
        self._latency_ms = max(0, round((received - frame_ts) / timedelta(milliseconds=1)))
        return tr

    # --- état ---------------------------------------------------------------------------------
    def engine_active(self) -> bool:
        """Vrai si le moteur a donné signe de vie récemment."""
        if self._last_signal is None:
            return False
        return (self.clock() - self._last_signal).total_seconds() <= self.config.engine_timeout_s

    def status(self) -> Status:
        """Construit l'état du système (source, caméra, moteur, latence)."""
        return Status(source=self.source, camera_connected=self.camera_probe(),
                      engine_active=self.engine_active(), latency_ms=self._latency_ms,
                      fps_after_selection=self._fps, video_url=self.config.video_url,
                      whep_url=self.config.whep_url)
