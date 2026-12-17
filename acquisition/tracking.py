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

VUES_AU_BORD_MINI = 2  # vu au bord avant et après une impulsion : il sort vraiment, ce n'est pas un signeur recentré puis perdu
LARGEUR_TROP_PROCHE = 0.8  # une boîte aussi large remplit l'image : trop proche, elle touche les deux bords sans sortir
MARGE_BORD = 0.03  # part de l'image : une boîte qui touche ce bord est en train de sortir du champ


class PtzTracker:
    """Recentre la caméra sur le signeur avec deux PID (pan et tilt), par impulsions ou en continu."""
    def __init__(self, ptz: PtzController, pan: PidConfig, tilt: PidConfig, enabled: bool = True,
                 tilt_enabled: bool = True, pulse_s: float | None = 0.3, settle_s: float = 1.3,
                 search_pulses: int = 0, startup_grace_s: float = 0.0, clock: Callable[[], float] = time.monotonic):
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
        self._limites = (pan.output_limit, tilt.output_limit)
        self._max_recherches = search_pulses
        self._recherches = 0
        self._sortie: tuple[float, float] | None = None  # (pan, tilt) vers le bord par lequel le signeur est sorti
        self._vues_au_bord = 0  # images fraîches consécutives où le signeur touche un bord
        self._grace, self._debut = startup_grace_s, None  # la grâce court dès la première image (le modèle met du temps à charger)

    def track(self, person: Box | None, frame_w: int, frame_h: int, dt: float) -> None:
        """Calcule et envoie la correction pan/tilt pour recentrer la zone du signeur ; cherche si personne n'est vu."""
        if not self.enabled:
            return
        now = self._clock()
        if self._debut is None:
            self._debut = now
        if now - self._debut < self._grace:
            return  # le détecteur n'est pas stabilisé : ni suivi ni recherche
        if self._pulse is not None and self._en_mouvement and now >= self._fin_impulsion:
            self.halt()
        if person is None:
            self._chercher()
            return
        if person.maintenue and self._pulse is not None:
            return  # boîte gardée par le lissage : elle date d'avant le mouvement, on n'agit pas dessus
        if self._pulse is not None and now < self._pret_a:
            return  # on laisse l'image rattraper le mouvement : elle montre encore la scène d'avant
        self._recherches = 0
        self._sortie = self._bord(person, frame_w, frame_h)
        self._vues_au_bord = self._vues_au_bord + 1 if self._sortie else 0
        if self._pulse is not None:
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

    def _bord(self, person: Box, frame_w: int, frame_h: int) -> tuple[float, float] | None:
        """Direction du bord touché par le signeur : s'il disparaît ensuite, c'est probablement par là qu'il est sorti
        (debout vite, la tête sort par le haut et MediaPipe ne voit plus personne pendant plusieurs secondes)."""
        pan = 0.0 if person.w >= LARGEUR_TROP_PROCHE * frame_w else \
            -self._limites[0] if person.x <= MARGE_BORD * frame_w else \
            self._limites[0] if person.x + person.w >= (1 - MARGE_BORD) * frame_w else 0.0
        tilt = self._limites[1] if self.tilt_enabled and person.y <= MARGE_BORD * frame_h else 0.0
        return (pan, tilt) if (pan or tilt) else None

    def _chercher(self) -> None:
        """Signeur perdu : quelques impulsions vers le bord par lequel il est sorti, puis arrêt."""
        if self._sortie is None or self._vues_au_bord < VUES_AU_BORD_MINI or self._recherches >= self._max_recherches or self._pulse is None:
            self.halt()
            return
        now = self._clock()
        if self._en_mouvement and now >= self._fin_impulsion:
            self.halt()
        if now < self._pret_a:
            return
        log.info("recherche t=%.2f pan=%.2f tilt=%.2f (%d/%d)", now, *self._sortie, self._recherches + 1, self._max_recherches)
        self._ptz.move(*self._sortie)
        self._en_mouvement = True
        self._recherches += 1
        self._fin_impulsion = now + self._pulse
        self._pret_a = now + self._pulse + self._attente

    def halt(self) -> None:
        """Remet les PID à zéro et arrête la caméra si elle bouge."""
        self._pid_pan.reset()
        self._pid_tilt.reset()
        if self._en_mouvement:
            self._ptz.stop()
            self._en_mouvement = False
