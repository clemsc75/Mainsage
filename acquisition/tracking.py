"""ACQ-04 : de la position du signeur à la commande pan/tilt.

Boucle lente par impulsions : l'image arrive avec ~0,6 s de retard (caméra, Wi-Fi, MediaMTX, OpenCV).
Un PID qui commande en continu voit donc une position périmée et oscille ; sur la vraie caméra,
la boucle continue a balayé la pièce (2026-12-11). Mesuré ce jour-là : image en retard de ~1,3 s, chaque
appel ONVIF coûte ~0,5 s, et la Q5 tourne à vitesse fixe dès qu'un ordre est non nul (~0,3 demi-largeur
d'image par impulsion de 0,3 s) : la zone morte doit donc dépasser la moitié d'un pas. On mesure, on tourne pendant une courte impulsion,
on arrête, puis on attend que l'image rattrape le mouvement avant de mesurer à nouveau.
"""

import logging
import time
from typing import Callable

from .framing import Box, center_offset
from .pid import Pid, PidConfig
from .ptz import PtzController

log = logging.getLogger(__name__)


class PtzTracker:
    def __init__(self, ptz: PtzController, pan: PidConfig, tilt: PidConfig, enabled: bool = True,
                 tilt_enabled: bool = True, pulse_s: float | None = 0.3, settle_s: float = 1.3,
                 clock: Callable[[], float] = time.monotonic):
        """pulse_s=None : commande continue à chaque image (sans impulsion ni attente)."""
        self._ptz = ptz
        self._pid_pan = Pid(pan)
        self._pid_tilt = Pid(tilt)
        self.enabled, self.tilt_enabled = enabled, tilt_enabled
        self._pulse, self._attente, self._clock = pulse_s, settle_s, clock
        self._en_mouvement = False
        self._fin_impulsion = 0.0
        self._pret_a = 0.0
        self._derniere_decision: float | None = None

    def track(self, person: Box | None, frame_w: int, frame_h: int, dt: float) -> None:
        if not self.enabled:
            return
        if person is None:
            self.halt()
            return
        now = self._clock()
        if self._pulse is not None:
            if self._en_mouvement and now >= self._fin_impulsion:
                self.halt()
            if now < self._pret_a:
                return  # on laisse l'image rattraper le mouvement
            if self._derniere_decision is not None:
                dt = max(now - self._derniere_decision, dt)
            self._derniere_decision = now
        ex, ey = center_offset(person, frame_w, frame_h)
        if person.tete_hors_champ:
            ey = -1.0  # la tête est sortie par le haut : on monte, quel que soit le centre du bas du corps visible
        pan = self._pid_pan.update(ex, dt)
        tilt = -self._pid_tilt.update(ey, dt) if self.tilt_enabled else 0.0  # image : y vers le bas ; ONVIF : tilt > 0 vers le haut
        (log.info if (pan or tilt) else log.debug)("décision t=%.2f ex=%.2f ey=%.2f pan=%.2f tilt=%.2f dt=%.2f", now if self._pulse is not None else self._clock(), ex, ey, pan, tilt, dt)
        if pan == 0.0 and tilt == 0.0:
            self.halt()  # une vitesse nulle n'arrête pas toujours la caméra : on envoie un vrai Stop
            return
        self._ptz.move(pan, tilt)
        self._en_mouvement = True
        if self._pulse is not None:
            self._fin_impulsion = now + self._pulse
            self._pret_a = now + self._pulse + self._attente

    def halt(self) -> None:
        self._pid_pan.reset()
        self._pid_tilt.reset()
        if self._en_mouvement:
            self._ptz.stop()
            self._en_mouvement = False
