"""Maintien et lissage de la boîte du signeur : le recadrage et le suivi ne sautent plus
quand le détecteur perd le signeur une image ou deux."""

from .errors import ConfigError
from .framing import Box


class BoxSmoother:
    """Lisse la zone du signeur (moyenne exponentielle) et la maintient quelques images quand la détection échoue."""
    def __init__(self, alpha: float = 0.5, hold_frames: int = 15):
        if not (0 < alpha <= 1):
            raise ConfigError(f"alpha de lissage hors de ]0, 1] : {alpha}")
        if hold_frames < 0:
            raise ConfigError(f"maintien négatif : {hold_frames}")
        self._alpha, self._hold = alpha, hold_frames
        self._etat: list[float] | None = None
        self._manques = 0
        self._tete_hors_champ = False

    def update(self, box: Box | None) -> Box | None:
        """Intègre la nouvelle détection (ou son absence) et renvoie la zone lissée, ou None si elle est perdue."""
        if box is not None:
            mesure = [box.x, box.y, box.w, box.h]
            a = self._alpha
            self._etat = mesure if self._etat is None else [(1 - a) * e + a * m for e, m in zip(self._etat, mesure)]
            self._manques = 0
            self._tete_hors_champ = box.tete_hors_champ
        elif self._etat is not None:
            self._manques += 1
            if self._manques > self._hold:
                self._etat = None
        return None if self._etat is None else Box(*(round(v) for v in self._etat), tete_hors_champ=self._tete_hors_champ,
                                                   maintenue=box is None)
