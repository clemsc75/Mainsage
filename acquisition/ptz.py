"""Interface du contrôleur pan/tilt, et faux contrôleur pour les tests."""

import math
from abc import ABC, abstractmethod

from .errors import PtzError


def valider_vitesse(pan: float, tilt: float) -> None:
    for v in (pan, tilt):
        if not math.isfinite(v) or abs(v) > 1.0:
            raise PtzError(f"vitesse hors de [-1, 1] : pan={pan}, tilt={tilt}")


class PtzController(ABC):
    @abstractmethod
    def move(self, pan: float, tilt: float) -> None:
        """Vitesses normalisées de -1 à 1 ; pan > 0 vers la droite, tilt > 0 vers le haut."""

    @abstractmethod
    def stop(self) -> None:
        """Arrête tout mouvement."""


class FakePtzController(PtzController):
    def __init__(self) -> None:
        self.commands: list[tuple[float, float]] = []
        self.stops = 0

    def move(self, pan: float, tilt: float) -> None:
        valider_vitesse(pan, tilt)
        self.commands.append((pan, tilt))

    def stop(self) -> None:
        self.stops += 1
