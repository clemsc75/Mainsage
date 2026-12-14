"""Déroulé guidé d'un mot : consigne et décompte, capture de durée fixe, pause, exemple suivant.

Machine à états pilotée par l'horloge : la capture s'arrête toute seule, le signeur n'a jamais
à toucher le clavier pendant ou juste après un geste (sinon ce geste serait enregistré).
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from ..errors import ConfigurationError
from .consignes import Consigne


class Phase(Enum):
    PREPARATION = "preparation"
    CAPTURE = "capture"
    PAUSE = "pause"
    TERMINE = "termine"


@dataclass(frozen=True)
class Etat:
    phase: Phase
    index: int
    total: int
    consigne: Consigne | None
    restant: float  # secondes avant la fin de la phase
    debut_capture: bool = False  # vrai une seule fois, à l'appel qui franchit le début de capture
    fin_capture: bool = False


class Guide:
    def __init__(self, signe: str, consignes: list[Consigne], preparation: float = 3.0,
                 duree: float = 3.0, pause: float = 1.0) -> None:
        if duree <= 0 or preparation < 0 or pause < 0:
            raise ConfigurationError("Durées de guidage invalides.")
        self.signe, self.consignes = signe, consignes
        self.preparation, self.duree, self.pause = preparation, duree, pause
        self._index = 0
        self._phase = Phase.PREPARATION if consignes else Phase.TERMINE
        self._debut_phase: float | None = None

    def _limite(self) -> float:
        return {Phase.PREPARATION: self.preparation, Phase.CAPTURE: self.duree, Phase.PAUSE: self.pause}[self._phase]

    def avancer(self, maintenant: float) -> Etat:
        if self._debut_phase is None:
            self._debut_phase = maintenant
        debut_capture = fin_capture = False
        while self._phase is not Phase.TERMINE and maintenant - self._debut_phase >= self._limite():
            self._debut_phase += self._limite()
            if self._phase is Phase.PREPARATION:
                self._phase, debut_capture = Phase.CAPTURE, True
            elif self._phase is Phase.CAPTURE:
                self._phase, fin_capture = Phase.PAUSE, True
            else:
                self._index += 1
                self._phase = Phase.PREPARATION if self._index < len(self.consignes) else Phase.TERMINE
        if self._phase is Phase.TERMINE:
            return Etat(Phase.TERMINE, self._index, len(self.consignes), None, 0.0, debut_capture, fin_capture)
        restant = self._limite() - (maintenant - self._debut_phase)
        return Etat(self._phase, self._index, len(self.consignes), self.consignes[self._index],
                    restant, debut_capture, fin_capture)
