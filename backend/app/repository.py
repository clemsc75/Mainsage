"""Accès à la base : sessions, reconnaissances, réglages (BCK-01, BCK-02, BCK-04)."""
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession, sessionmaker

from .db import AlternativeRow, RecognitionRow, SessionRow, SettingRow
from .errors import NotFoundError
from .schemas import Candidate, Session, Settings, Translation

SETTINGS_KEY = "settings"


def _session(row: SessionRow) -> Session:
    return Session(id=row.id, started_at=row.started_at, ended_at=row.ended_at, mode=row.mode)


def _translation(row: RecognitionRow) -> Translation:
    return Translation(
        id=row.id, session_id=row.session_id, timestamp=row.timestamp, frame_timestamp=row.frame_timestamp,
        start_frame=row.start_frame, end_frame=row.end_frame, top=Candidate(label=row.label, p=row.confidence),
        alternatives=[Candidate(label=a.label, p=a.p) for a in row.alternatives],
        recognized=row.recognized, mode=row.mode, model_version=row.model_version)


class Repository:
    """Accès à la base : réglages, sessions et reconnaissances."""
    def __init__(self, factory: sessionmaker[DbSession]):
        self._factory = factory

    # --- réglages -----------------------------------------------------------------------------
    def load_settings(self) -> Settings:
        """Lit les réglages enregistrés (valeurs par défaut si absents)."""
        with self._factory() as db:
            row = db.get(SettingRow, SETTINGS_KEY)
            return Settings.model_validate_json(row.value) if row else Settings()

    def save_settings(self, settings: Settings) -> Settings:
        """Enregistre les réglages et les renvoie."""
        with self._factory.begin() as db:
            row = db.get(SettingRow, SETTINGS_KEY)
            if row:
                row.value = settings.model_dump_json()
            else:
                db.add(SettingRow(key=SETTINGS_KEY, value=settings.model_dump_json()))
        return settings

    # --- sessions et reconnaissances -----------------------------------------------------------
    def add_recognition(self, *, session_id: str, timestamp: datetime, received_at: datetime,
                        frame_timestamp: datetime, start_frame: int, end_frame: int, top: Candidate,
                        alternatives: list[Candidate], recognized: bool, mode: str,
                        model_version: str) -> Translation:
        """Enregistre une reconnaissance et ses alternatives, en créant la session si besoin (une seule session ouverte à la fois)."""
        with self._factory.begin() as db:
            if db.get(SessionRow, session_id) is None:
                for open_row in db.scalars(select(SessionRow).where(SessionRow.ended_at.is_(None))):
                    open_row.ended_at = received_at  # une seule session en cours à la fois
                db.add(SessionRow(id=session_id, started_at=received_at, mode=mode))
                db.flush()  # la clé étrangère de la reconnaissance doit exister
            row = RecognitionRow(
                session_id=session_id, timestamp=timestamp, received_at=received_at,
                frame_timestamp=frame_timestamp, start_frame=start_frame, end_frame=end_frame,
                label=top.label, confidence=top.p, recognized=recognized, mode=mode,
                model_version=model_version,
                alternatives=[AlternativeRow(rank=i, label=a.label, p=a.p) for i, a in enumerate(alternatives)])
            db.add(row)
            db.flush()
            return _translation(row)

    def list_sessions(self) -> list[Session]:
        """Liste les sessions par date de début."""
        with self._factory() as db:
            rows = db.scalars(select(SessionRow).order_by(SessionRow.started_at, SessionRow.id))
            return [_session(r) for r in rows]

    def current_session(self) -> Session:
        """Session la plus récente ; lève NotFoundError s'il n'y en a aucune."""
        with self._factory() as db:
            row = db.scalars(select(SessionRow).order_by(SessionRow.started_at.desc(), SessionRow.id.desc())
                             .limit(1)).first()
            if row is None:
                raise NotFoundError("Aucune session en cours")
            return _session(row)

    def recognitions(self, session_id: str) -> list[Translation]:
        """Reconnaissances d'une session ; lève NotFoundError si elle est inconnue."""
        with self._factory() as db:
            if db.get(SessionRow, session_id) is None:
                raise NotFoundError("Session inconnue")
            rows = db.scalars(select(RecognitionRow).where(RecognitionRow.session_id == session_id)
                              .order_by(RecognitionRow.id))
            return [_translation(r) for r in rows]
