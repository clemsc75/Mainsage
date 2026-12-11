"""ACQ-03 : détection de personne derrière une interface remplaçable."""

from abc import ABC, abstractmethod

import cv2
import numpy as np

from .framing import Box, upper_body

LARGEUR_DETECTION = 320
FENETRE_HOG = (64, 128)  # largeur, hauteur minimales de l'image pour le détecteur par défaut


class PersonDetector(ABC):
    @abstractmethod
    def detect(self, image: np.ndarray) -> Box | None:
        """Zone du signeur (tête, buste, mains visibles), ou None."""

    def close(self) -> None:
        """Libère les ressources du détecteur."""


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
        entiere = Box(int(x / echelle), int(y / echelle), int(bw / echelle), int(bh / echelle))
        return upper_body(entiere)


# Points de posture MediaPipe : 0 nez, 11-12 épaules, 13-14 coudes, 15-22 poignets et doigts, 23-24 hanches.
_POINTS_SIGNEUR = (0, *range(11, 25))
_VISIBILITE_MINI = 0.5
_VISIBILITE_ANCRES = 0.6  # nez et deux épaules : sans eux, ce n'est pas un signeur (tee-shirt sur un cintre, sac…)
_POINTS_MINI = 3
_BASSIN = (23, 24)  # sans tête ni épaules mais avec le bassin : le signeur s'est levé, sa tête est hors champ
_ALLONGEMENT_TETE = 0.6  # le nez est au milieu du visage : on remonte de cette part de la distance nez-épaules


class PoseDetector(PersonDetector):
    """Zone du signeur d'après la posture (MediaPipe Pose, modèle léger) : fonctionne assis et cadré au buste."""

    def __init__(self, pose=None):
        if pose is None:
            import mediapipe as mp  # import tardif : lourd, inutile aux tests des autres modules

            pose = mp.solutions.pose.Pose(model_complexity=0, smooth_landmarks=True,
                                          min_detection_confidence=0.5, min_tracking_confidence=0.5)
        self._pose = pose

    def detect(self, image: np.ndarray) -> Box | None:
        h, w = image.shape[:2]
        petite = cv2.resize(image, (LARGEUR_DETECTION, round(h * LARGEUR_DETECTION / w))) if w > LARGEUR_DETECTION else image
        resultat = self._pose.process(cv2.cvtColor(petite, cv2.COLOR_BGR2RGB))
        if resultat.pose_landmarks is None:
            return None
        points = resultat.pose_landmarks.landmark
        tete_hors_champ = any(points[i].visibility < _VISIBILITE_ANCRES for i in (0, 11, 12))
        if tete_hors_champ and any(points[i].visibility < _VISIBILITE_ANCRES for i in _BASSIN):
            return None
        indices = (*_POINTS_SIGNEUR, *range(25, 29)) if tete_hors_champ else _POINTS_SIGNEUR  # jambes comprises quand on ne voit qu'elles
        visibles = [points[i] for i in indices if points[i].visibility >= _VISIBILITE_MINI]
        if len(visibles) < _POINTS_MINI:
            return None
        xs, ys = [p.x * w for p in visibles], [p.y * h for p in visibles]
        haut = min(ys)
        epaules = [points[i].y * h for i in (11, 12) if points[i].visibility >= _VISIBILITE_MINI]
        if points[0].visibility >= _VISIBILITE_MINI and epaules:
            haut = min(haut, points[0].y * h - _ALLONGEMENT_TETE * (sum(epaules) / len(epaules) - points[0].y * h))
        x0, x1 = max(min(xs), 0.0), min(max(xs), float(w))
        y0, y1 = max(haut, 0.0), min(max(ys), float(h))
        if x1 - x0 < 1 or y1 - y0 < 1:
            return None
        return Box(int(x0), int(y0), int(x1 - x0), int(y1 - y0), tete_hors_champ=tete_hors_champ)

    def close(self) -> None:
        self._pose.close()
