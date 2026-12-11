"""ACQ-04 : de la position du signeur à la commande pan/tilt."""

from .framing import Box, center_offset
from .pid import Pid, PidConfig
from .ptz import PtzController


class PtzTracker:
    def __init__(self, ptz: PtzController, pan: PidConfig, tilt: PidConfig, enabled: bool = True,
                 tilt_enabled: bool = True):
        self._ptz = ptz
        self._pid_pan = Pid(pan)
        self._pid_tilt = Pid(tilt)
        self.enabled, self.tilt_enabled = enabled, tilt_enabled
        self._en_mouvement = False

    def track(self, person: Box | None, frame_w: int, frame_h: int, dt: float) -> None:
        if not self.enabled:
            return
        if person is None:
            self.halt()
            return
        ex, ey = center_offset(person, frame_w, frame_h)
        pan = self._pid_pan.update(ex, dt)
        tilt = -self._pid_tilt.update(ey, dt) if self.tilt_enabled else 0.0  # image : y vers le bas ; ONVIF : tilt > 0 vers le haut
        if pan == 0.0 and tilt == 0.0:
            self.halt()  # une vitesse nulle n'arrête pas toujours la caméra : on envoie un vrai Stop
            return
        self._ptz.move(pan, tilt)
        self._en_mouvement = True

    def halt(self) -> None:
        self._pid_pan.reset()
        self._pid_tilt.reset()
        if self._en_mouvement:
            self._ptz.stop()
            self._en_mouvement = False
