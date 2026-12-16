"""Contrôle de lecture de l'outil de débogage : lecture, pause, pas à pas (avant et arrière)."""
from __future__ import annotations

from collections import deque

from .publieur import TrameDebug


class ControleLecture:
    def __init__(self, taille: int = 600) -> None:
        self._trames: deque[TrameDebug] = deque(maxlen=taille)
        self._pause = False
        self._position = -1  # index dans le tampon pendant la pause

    @property
    def en_pause(self) -> bool:
        return self._pause

    def ajouter(self, trame: TrameDebug) -> None:
        if self._pause and len(self._trames) == self._trames.maxlen and self._position > 0:
            self._position -= 1  # le tampon a glissé : on garde la même trame
        self._trames.append(trame)

    def courante(self) -> TrameDebug | None:
        if not self._trames:
            return None
        return self._trames[self._position] if self._pause else self._trames[-1]

    def pause(self) -> None:
        self._pause = True
        self._position = len(self._trames) - 1

    def reprendre(self) -> None:
        self._pause = False

    def pas(self, sens: int = 1) -> TrameDebug | None:
        if not self._pause:
            self.pause()
        self._position = min(max(self._position + sens, 0), len(self._trames) - 1)
        return self.courante()
