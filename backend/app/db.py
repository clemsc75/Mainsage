"""Base SQLite via SQLAlchemy 2 (BCK-02) : modèle minimal du cahier §5 (session, recognition, alternative, setting)."""
from datetime import datetime, timezone
from pathlib import Path

from alembic import command
from alembic.config import Config as AlembicConfig
from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text, create_engine, event
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.pool import StaticPool
from sqlalchemy.types import TypeDecorator

MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"


class UTCDateTime(TypeDecorator):
    """SQLite ne garde pas le fuseau : on stocke en UTC et on le restitue à la lecture."""
    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):
        """Convertit la date en UTC sans fuseau avant l'écriture en base."""
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).replace(tzinfo=None)

    def process_result_value(self, value, dialect):
        """Redonne le fuseau UTC à la date lue en base."""
        return None if value is None else value.replace(tzinfo=timezone.utc)


class Base(DeclarativeBase):
    """Classe de base des tables SQLAlchemy."""
    pass


class SessionRow(Base):
    """Table des sessions de traduction."""
    __tablename__ = "sessions"
    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    started_at: Mapped[datetime] = mapped_column(UTCDateTime)
    ended_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    mode: Mapped[str] = mapped_column(String(10), default="word")


class RecognitionRow(Base):
    """Table des reconnaissances (un signe reconnu par ligne)."""
    __tablename__ = "recognitions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"), index=True)
    timestamp: Mapped[datetime] = mapped_column(UTCDateTime)  # horodatage du moteur
    received_at: Mapped[datetime] = mapped_column(UTCDateTime)  # horodatage du backend (BCK-01)
    frame_timestamp: Mapped[datetime] = mapped_column(UTCDateTime)  # image où le signe se termine
    start_frame: Mapped[int] = mapped_column(Integer)
    end_frame: Mapped[int] = mapped_column(Integer)
    label: Mapped[str] = mapped_column(String(200))
    confidence: Mapped[float] = mapped_column(Float)
    recognized: Mapped[bool] = mapped_column(default=True)
    mode: Mapped[str] = mapped_column(String(10), default="word")
    model_version: Mapped[str] = mapped_column(String(50))
    alternatives: Mapped[list["AlternativeRow"]] = relationship(
        cascade="all, delete-orphan", order_by="AlternativeRow.rank", lazy="selectin")


class AlternativeRow(Base):
    """Table des alternatives proposées pour chaque reconnaissance."""
    __tablename__ = "alternatives"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    recognition_id: Mapped[int] = mapped_column(ForeignKey("recognitions.id", ondelete="CASCADE"), index=True)
    rank: Mapped[int] = mapped_column(Integer)
    label: Mapped[str] = mapped_column(String(200))
    p: Mapped[float] = mapped_column(Float)


class SettingRow(Base):
    """Table clé-valeur des réglages (valeur en JSON)."""
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(50), primary_key=True)
    value: Mapped[str] = mapped_column(Text)  # JSON


def _is_memory(url: str) -> bool:
    return make_url(url).database in (None, "", ":memory:")


def make_engine(url: str) -> Engine:
    """Crée le moteur SQLAlchemy (SQLite, dossier créé au besoin)."""
    if _is_memory(url):
        engine = create_engine(url, connect_args={"check_same_thread": False}, poolclass=StaticPool)
    else:
        Path(make_url(url).database).parent.mkdir(parents=True, exist_ok=True)
        engine = create_engine(url, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _pragmas(dbapi_conn, _):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        if not _is_memory(url):
            cur.execute("PRAGMA journal_mode=WAL")
        cur.close()

    return engine


def init_db(engine: Engine, url: str) -> None:
    """Fichier : migrations Alembic (source de vérité du schéma). Mémoire : création directe (tests)."""
    if _is_memory(url):
        Base.metadata.create_all(engine)
        return
    cfg = AlembicConfig()
    cfg.set_main_option("script_location", str(MIGRATIONS_DIR))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(cfg, "head")
