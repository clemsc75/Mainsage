"""Vocabulaire des signes : lu depuis un fichier de configuration, jamais figé dans le code."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .errors import ConfigurationError


@dataclass(frozen=True)
class Vocabulaire:
    signes: tuple[str, ...]

    def __post_init__(self) -> None:
        if not self.signes:
            raise ConfigurationError("Le vocabulaire est vide.")
        if len(set(self.signes)) != len(self.signes):
            raise ConfigurationError("Le vocabulaire contient des doublons.")

    @classmethod
    def depuis_fichier(cls, chemin: Path | str) -> "Vocabulaire":
        try:
            donnees = json.loads(Path(chemin).read_text(encoding="utf-8"))
            signes = tuple(str(s) for s in donnees["signes"])
        except (OSError, ValueError, KeyError, TypeError) as e:
            raise ConfigurationError(f"Vocabulaire illisible ({chemin}) : {e}") from e
        return cls(signes)

    def avec(self, signe: str) -> "Vocabulaire":
        """Nouveau vocabulaire avec un mot de plus (en minuscules, sans espaces autour)."""
        mot = signe.strip().lower()
        if not mot:
            raise ConfigurationError("Le mot à ajouter est vide.")
        if mot in self.signes:
            raise ConfigurationError(f"Le mot {mot!r} est déjà dans le vocabulaire.")
        return Vocabulaire((*self.signes, mot))

    def ecrire(self, chemin: Path | str) -> None:
        chemin = Path(chemin)
        try:
            donnees = json.loads(chemin.read_text(encoding="utf-8")) if chemin.exists() else {}
            donnees["signes"] = list(self.signes)
            chemin.write_text(json.dumps(donnees, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        except (OSError, ValueError) as e:
            raise ConfigurationError(f"Vocabulaire non écrit ({chemin}) : {e}") from e

    def __len__(self) -> int:
        return len(self.signes)

    def index(self, signe: str) -> int:
        try:
            return self.signes.index(signe)
        except ValueError as e:
            raise ConfigurationError(f"Signe inconnu : {signe!r}") from e

    def etiquette(self, i: int) -> str:
        return self.signes[i]
