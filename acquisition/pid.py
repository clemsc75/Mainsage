"""ACQ-04 : régulateur PID avec zone morte, sortie bornée et anti-emballement."""

import math
from dataclasses import dataclass

from .errors import ConfigError


@dataclass(frozen=True)
class PidConfig:
    """Gains et limites d'un régulateur PID : kp, ki, kd, zone morte et bornes de sortie et d'intégrale."""
    kp: float
    ki: float
    kd: float
    dead_zone: float
    output_limit: float
    integral_limit: float

    def __post_init__(self) -> None:
        for nom in ("kp", "ki", "kd", "dead_zone", "output_limit", "integral_limit"):
            if not math.isfinite(getattr(self, nom)):
                raise ConfigError(f"{nom} doit être un nombre fini")
        if self.dead_zone < 0:
            raise ConfigError("dead_zone doit être positive ou nulle")
        if self.output_limit <= 0 or self.integral_limit <= 0:
            raise ConfigError("output_limit et integral_limit doivent être positives")


def _borne(valeur: float, limite: float) -> float:
    return max(-limite, min(limite, valeur))


class Pid:
    """Régulateur PID avec zone morte, sortie bornée et intégrale limitée (anti-emballement)."""
    def __init__(self, config: PidConfig):
        self.config = config
        self.reset()

    def reset(self) -> None:
        """Remet à zéro l'intégrale et l'erreur précédente."""
        self._integrale = 0.0
        self._erreur_precedente: float | None = None

    def update(self, error: float, dt: float) -> float:
        """Calcule la commande pour l'erreur donnée et le temps écoulé dt (secondes) ; renvoie 0 dans la zone morte."""
        if not (dt > 0 and math.isfinite(dt)):
            raise ValueError(f"dt doit être strictement positif : {dt}")
        c = self.config
        if abs(error) <= c.dead_zone:
            self.reset()
            return 0.0
        self._integrale = _borne(self._integrale + error * dt, c.integral_limit)
        derivee = 0.0 if self._erreur_precedente is None else (error - self._erreur_precedente) / dt
        self._erreur_precedente = error
        return _borne(c.kp * error + c.ki * self._integrale + c.kd * derivee, c.output_limit)
