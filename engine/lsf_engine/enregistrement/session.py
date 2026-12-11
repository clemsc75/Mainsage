"""Session d'enregistrement : consentement, nommage des exemples, métadonnées.

RGPD : le signeur est désigné par un code anonyme (s01, s02…), jamais par son nom ;
l'enregistrement est refusé sans consentement écrit.
"""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from ..errors import ConsentementError
from ..vocabulaire import Vocabulaire

_CODE_SIGNEUR = re.compile(r"^s\d{2,3}$")


def nom_de_dossier(signe: str) -> str:
    """'ça va' -> 'ca-va' : sans accent, espace ni caractère spécial."""
    sans_accent = unicodedata.normalize("NFKD", signe).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", sans_accent.lower()).strip("-")


class SessionEnregistrement:
    def __init__(
        self,
        racine: Path | str,
        vocabulaire: Vocabulaire,
        signeur_id: str,
        consentement_ecrit: bool,
    ) -> None:
        if not consentement_ecrit:
            raise ConsentementError("Consentement écrit du signeur obligatoire avant d'enregistrer.")
        if not _CODE_SIGNEUR.match(signeur_id):
            raise ConsentementError("Le signeur doit être désigné par un code anonyme (ex. s01).")
        self.racine = Path(racine)
        self.vocabulaire = vocabulaire
        self.signeur_id = signeur_id

    def prochain_chemin(self, signe: str) -> Path:
        self.vocabulaire.index(signe)  # lève ConfigurationError si inconnu
        dossier = self.racine / "videos" / nom_de_dossier(signe)
        existants = list(dossier.glob(f"{self.signeur_id}_*.mp4")) if dossier.exists() else []
        meta = self._numeros_meta(signe)
        numero = max([len(existants), *meta], default=0) + 1
        return dossier / f"{self.signeur_id}_{numero:03d}.mp4"

    def _numeros_meta(self, signe: str) -> list[int]:
        fichier = self.racine / "meta.jsonl"
        if not fichier.exists():
            return []
        numeros = []
        for ligne in fichier.read_text(encoding="utf-8").splitlines():
            m = json.loads(ligne)
            if m["signe"] == signe and m["signeur"] == self.signeur_id:
                numeros.append(int(Path(m["fichier"]).stem.split("_")[1]))
        return numeros

    def enregistrer_meta(self, signe: str, chemin: Path, nb_images: int, fps: float) -> None:
        ligne = {
            "signe": signe,
            "signeur": self.signeur_id,
            "consentement_ecrit": True,
            "fichier": chemin.relative_to(self.racine).as_posix(),
            "nb_images": nb_images,
            "fps": fps,
            "date": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        self.racine.mkdir(parents=True, exist_ok=True)
        with (self.racine / "meta.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(ligne, ensure_ascii=False) + "\n")
