"""Contrôle de lecture de l'outil de débogage : lecture, pause, pas à pas (avant et arrière)."""
from __future__ import annotations

from collections import deque

from .publieur import TrameDebug


class ControleLecture:
    """Tampon de trames de débogage avec pause et pas à pas."""
    def __init__(self, taille: int = 600) -> None:
        self._trames: deque[TrameDebug] = deque(maxlen=taille)
        self._pause = False
        self._position = -1  # index dans le tampon pendant la pause

    @property
    def en_pause(self) -> bool:
        """Vrai si la lecture est en pause."""
        return self._pause

    def ajouter(self, trame: TrameDebug) -> None:
        """Ajoute une trame au tampon (les plus anciennes sont écartées)."""
        if self._pause and len(self._trames) == self._trames.maxlen and self._position > 0:
            self._position -= 1  # le tampon a glissé : on garde la même trame
        self._trames.append(trame)

    def courante(self) -> TrameDebug | None:
        """Trame à afficher : la dernière en direct, la trame choisie en pause ; None si vide."""
        if not self._trames:
            return None
        return self._trames[self._position] if self._pause else self._trames[-1]

    def pause(self) -> None:
        """Met en pause sur la dernière trame."""
        self._pause = True
        self._position = len(self._trames) - 1

    def reprendre(self) -> None:
        """Reprend la lecture en direct."""
        self._pause = False

    def pas(self, sens: int = 1) -> TrameDebug | None:
        """Déplace la trame affichée de `sens` images (met en pause si besoin) et la renvoie."""
        if not self._pause:
            self.pause()
        self._position = min(max(self._position + sens, 0), len(self._trames) - 1)
        return self.courante()
