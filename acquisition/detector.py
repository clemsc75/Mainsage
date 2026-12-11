"""ACQ-03 : détection de personne derrière une interface remplaçable."""

from abc import ABC, abstractmethod

import cv2
import numpy as np

from .framing import Box

LARGEUR_DETECTION = 320
FENETRE_HOG = (64, 128)  # largeur, hauteur minimales de l'image pour le détecteur par défaut


class PersonDetector(ABC):
    @abstractmethod
    def detect(self, image: np.ndarray) -> Box | None:
        """Boîte de la personne principale, ou None."""


class FakePersonDetector(PersonDetector):
    def __init__(self, boxes: list[Box | None]):
        self._boxes = list(boxes)

    def detect(self, image: np.ndarray) -> Box | None:
        return self._boxes.pop(0) if self._boxes else None


class HogPersonDetector(PersonDetector):
    """Détecteur HOG d'OpenCV : léger, sans modèle à télécharger, sans GPU."""

    def __init__(self) -> None:
        self._hog = cv2.HOGDescriptor()
        self._hog.setSVMDetector(cv2.HOGDescriptor_getDefaultPeopleDetector())

    def detect(self, image: np.ndarray) -> Box | None:
        h, w = image.shape[:2]
        if w < FENETRE_HOG[0] or h < FENETRE_HOG[1]:
            return None
        echelle = LARGEUR_DETECTION / w if w > LARGEUR_DETECTION else 1.0
        petite = cv2.resize(image, None, fx=echelle, fy=echelle) if echelle != 1.0 else image
        boites, _ = self._hog.detectMultiScale(petite, winStride=(8, 8))
        if len(boites) == 0:
            return None
        x, y, bw, bh = max(boites, key=lambda b: int(b[2]) * int(b[3]))
        return Box(int(x / echelle), int(y / echelle), int(bw / echelle), int(bh / echelle))
