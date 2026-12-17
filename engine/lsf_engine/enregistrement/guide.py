"""Déroulé guidé d'un mot : consigne et décompte, capture de durée fixe, pause, exemple suivant.

Machine à états pilotée par l'horloge : la capture s'arrête toute seule, le signeur n'a jamais
à toucher le clavier pendant ou juste après un geste (sinon ce geste serait enregistré).

Mode manuel : chaque exemple commence par une attente indéfinie (`lancer`), le décompte ne démarre
qu'après, et la fin de la capture ouvre une relecture indéfinie (`garder` ou `refaire`).
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from ..errors import ConfigurationError
from .consignes import Consigne


class Phase(Enum):
    """Phases d'un exemple guidé : préparation, capture, pause, attente, relecture, terminé."""
    PREPARATION = "preparation"
    CAPTURE = "capture"
    PAUSE = "pause"
    ATTENTE = "attente"  # mode manuel : le signeur n'a pas encore lancé l'exemple
    RELECTURE = "relecture"  # mode manuel : le clip vient d'être filmé, à garder ou à supprimer
    TERMINE = "termine"


@dataclass(frozen=True)
class Etat:
    """État du guide à un instant : phase, position, consigne, temps restant."""
    phase: Phase
    index: int
    total: int
    consigne: Consigne | None
    restant: float  # secondes avant la fin de la phase
    debut_capture: bool = False  # vrai une seule fois, à l'appel qui franchit le début de capture
    fin_capture: bool = False


class Guide:
    """Machine à états qui enchaîne les exemples d'un signe (préparation, capture, pause) selon le temps écoulé."""
    def __init__(self, signe: str, consignes: list[Consigne], preparation: float = 3.0,
                 duree: float = 3.0, pause: float = 1.0, manuel: bool = False) -> None:
        if duree <= 0 or preparation < 0 or pause < 0:
            raise ConfigurationError("Durées de guidage invalides.")
        self.signe, self.consignes = signe, consignes
        self.preparation, self.duree, self.pause, self.manuel = preparation, duree, pause, manuel
        self._index = 0
        self._phase = self._phase_initiale() if consignes else Phase.TERMINE
        self._debut_phase: float | None = None

    def _phase_initiale(self) -> Phase:
        return Phase.ATTENTE if self.manuel else Phase.PREPARATION

    def _limite(self) -> float:
        if self._phase in (Phase.ATTENTE, Phase.RELECTURE):
            return float("inf")
        return {Phase.PREPARATION: self.preparation, Phase.CAPTURE: self.duree, Phase.PAUSE: self.pause}[self._phase]

    def lancer(self, maintenant: float) -> None:
        """Mode manuel : le signeur a demandé le départ ; le décompte commence à `maintenant`."""
        if self._phase is Phase.ATTENTE:
            self._phase, self._debut_phase = Phase.PREPARATION, maintenant

    def garder(self) -> None:
        """Mode manuel : le clip est bon, on passe à l'exemple suivant."""
        if self._phase is Phase.RELECTURE:
            self._index += 1
            self._phase = self._phase_initiale() if self._index < len(self.consignes) else Phase.TERMINE

    def refaire(self) -> None:
        """Mode manuel : le clip est mauvais (supprimé), on reprend la même consigne."""
        if self._phase is Phase.RELECTURE:
            self._phase = Phase.ATTENTE

    def avancer(self, maintenant: float) -> Etat:
        """Fait avancer le guide à l'instant donné (secondes) et renvoie son état."""
        if self._debut_phase is None:
            self._debut_phase = maintenant
        debut_capture = fin_capture = False
        while self._phase is not Phase.TERMINE and maintenant - self._debut_phase >= self._limite():
            self._debut_phase += self._limite()
            if self._phase is Phase.PREPARATION:
                self._phase, debut_capture = Phase.CAPTURE, True
            elif self._phase is Phase.CAPTURE:
                self._phase, fin_capture = (Phase.RELECTURE if self.manuel else Phase.PAUSE), True
            else:
                self._index += 1
                self._phase = self._phase_initiale() if self._index < len(self.consignes) else Phase.TERMINE
        if self._phase is Phase.TERMINE:
            return Etat(Phase.TERMINE, self._index, len(self.consignes), None, 0.0, debut_capture, fin_capture)
        restant = 0.0 if self._phase in (Phase.ATTENTE, Phase.RELECTURE) else self._limite() - (maintenant - self._debut_phase)
        return Etat(self._phase, self._index, len(self.consignes), self.consignes[self._index],
                    restant, debut_capture, fin_capture)
