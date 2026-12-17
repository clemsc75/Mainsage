"""Configuration lue dans l'environnement (jamais de valeur sensible dans le code)."""
import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Config:
    """Réglages du backend (base, dossier d'envoi, adresses vidéo, MediaMTX, délais)."""
    db_url: str = "sqlite:///data/mainsage.db"
    upload_dir: Path = Path("data/uploads")
    max_upload_mb: int = 500
    video_url: str = "http://localhost:8889/cam"
    whep_url: str = "http://localhost:8889/cam/whep"
    mediamtx_api: str = "http://localhost:9997"
    camera_path: str = "cam"
    engine_timeout_s: float = 30.0
    cors_origins: tuple[str, ...] = ("*",)

    @classmethod
    def from_env(cls) -> "Config":
        """Construit la configuration depuis les variables d'environnement MAINSAGE_*."""
        d = cls()
        env = os.environ.get
        return cls(
            db_url=env("MAINSAGE_DB_URL", d.db_url),
            upload_dir=Path(env("MAINSAGE_UPLOAD_DIR", str(d.upload_dir))),
            max_upload_mb=int(env("MAINSAGE_MAX_UPLOAD_MB", d.max_upload_mb)),
            video_url=env("MAINSAGE_VIDEO_URL", d.video_url),
            whep_url=env("MAINSAGE_WHEP_URL", d.whep_url),
            mediamtx_api=env("MAINSAGE_MEDIAMTX_API", d.mediamtx_api),
            camera_path=env("MAINSAGE_CAMERA_PATH", d.camera_path),
            engine_timeout_s=float(env("MAINSAGE_ENGINE_TIMEOUT_S", d.engine_timeout_s)),
            cors_origins=tuple(o.strip() for o in env("MAINSAGE_CORS_ORIGINS", "*").split(",") if o.strip()),
        )
