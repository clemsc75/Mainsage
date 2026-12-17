"""Fichier vidéo envoyé depuis le navigateur comme source (ACQ-01, WEB-04)."""
import re
import uuid
from pathlib import Path

from fastapi import UploadFile
from fastapi.concurrency import run_in_threadpool

from .errors import UploadError

ALLOWED_EXTENSIONS = {".mp4", ".avi", ".mov", ".mkv", ".webm", ".m4v"}
CHUNK = 1024 * 1024


def clean_name(filename: str | None) -> str:
    """Nom d'affichage : dernier élément du chemin, sans caractère de contrôle, borné."""
    name = Path((filename or "video").replace("\\", "/")).name
    name = re.sub(r"[\x00-\x1f\x7f]", "", name).strip()
    return name[:120] or "video"


async def save_upload(file: UploadFile, directory: Path, max_bytes: int) -> tuple[str, Path]:
    """Enregistre sous un nom aléatoire. Renvoie (nom d'affichage, chemin). Refuse extension et taille."""
    name = clean_name(file.filename)
    ext = Path(name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise UploadError(f"Extension refusée : {ext or 'aucune'}", 415)
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / f"{uuid.uuid4().hex}{ext}"
    size = 0
    try:
        with target.open("wb") as out:
            while chunk := await file.read(CHUNK):
                size += len(chunk)
                if size > max_bytes:
                    raise UploadError("Fichier trop volumineux", 413)
                await run_in_threadpool(out.write, chunk)
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    return name, target
