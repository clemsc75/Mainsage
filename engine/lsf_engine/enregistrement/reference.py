"""Geste de référence rejoué en boucle pendant l'attente, pour se souvenir de quoi faire.

Les vidéos viennent du jeu public de démonstration (parlr/lsf-data), lu en local seulement.
"""
from __future__ import annotations

import json
import unicodedata
from pathlib import Path

import numpy as np


class BoucleDemo:
    """Rejoue en boucle les images d'une démonstration à une cadence donnée."""
    def __init__(self, images: list[np.ndarray], fps: float) -> None:
        if not images or fps <= 0:
            raise ValueError("Une démonstration demande au moins une image et une cadence positive.")
        self._images, self._fps = images, fps
        self._debut = 0.0

    def redemarrer(self, maintenant: float) -> None:
        """Relance la démonstration depuis le début à l'instant donné."""
        self._debut = maintenant

    def image(self, maintenant: float) -> np.ndarray:
        """Image de la démonstration à afficher à l'instant donné."""
        i = int((maintenant - self._debut) * self._fps) % len(self._images)
        return self._images[i]


def trouver_demos(racine: Path | str, signe: str) -> list[Path]:
    """Vidéos de référence existantes pour ce mot dans le dépôt parlr cloné."""
    racine = Path(racine)
    index = racine / "vocabulaire.json"
    if not index.exists():
        return []
    entrees = json.loads(index.read_text(encoding="utf-8"))
    chemins = (racine / "videos" / e["video"] for e in entrees if e["key"].lower() == signe.lower())
    return [c for c in chemins if c.exists()]


def ajuster(image: np.ndarray, largeur: int, hauteur: int) -> np.ndarray:
    """Image de taille exactement `largeur` x `hauteur` : proportions gardées, bandes noires autour.

    Le recadrage de l'acquisition change de taille d'une image à l'autre ; sans cadre fixe, la fenêtre saute.
    """
    import cv2

    h, w = image.shape[:2]
    echelle = min(largeur / w, hauteur / h)
    nw, nh = max(1, round(w * echelle)), max(1, round(h * echelle))
    redim = cv2.resize(image, (nw, nh))
    cadre = np.zeros((hauteur, largeur, 3), np.uint8)
    x, y = (largeur - nw) // 2, (hauteur - nh) // 2
    cadre[y:y + nh, x:x + nw] = redim
    return cadre


def _normaliser(texte: str) -> str:
    return unicodedata.normalize("NFKD", texte).encode("ascii", "ignore").decode().lower().strip()


def rechercher_signes(racine: Path | str, texte: str, limite: int = 15) -> list[str]:
    """Signes de la base parlr contenant `texte` (sans accent ni casse) ; ceux qui commencent par lui d'abord."""
    index = Path(racine) / "vocabulaire.json"
    if not index.exists() or not (cherche := _normaliser(texte)):
        return []
    cles = sorted({e["key"] for e in json.loads(index.read_text(encoding="utf-8"))}, key=_normaliser)
    debut = [c for c in cles if _normaliser(c).startswith(cherche)]
    milieu = [c for c in cles if cherche in _normaliser(c) and c not in debut]
    return (debut + milieu)[:limite]


def panneau_vide(largeur: int, hauteur: int) -> np.ndarray:
    """Image noire de la taille demandée, à afficher quand il n'y a pas de démonstration."""
    return np.zeros((hauteur, largeur, 3), np.uint8)


def composer(direct: np.ndarray, demo: np.ndarray | None) -> np.ndarray:
    """Place la démonstration à droite de l'image en direct, à la même hauteur."""
    if demo is None:
        return direct
    import cv2

    h = direct.shape[0]
    largeur = max(1, round(demo.shape[1] * h / demo.shape[0]))
    return np.hstack([direct, cv2.resize(demo, (largeur, h))])


def charger_demo(chemin: Path, largeur_max: int = 480) -> BoucleDemo:
    """Charge toutes les images de la vidéo (réduites) pour les rejouer sans relire le fichier."""
    import cv2

    cap = cv2.VideoCapture(str(chemin))
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
    images = []
    while True:
        ok, image = cap.read()
        if not ok:
            break
        if image.shape[1] > largeur_max:
            echelle = largeur_max / image.shape[1]
            image = cv2.resize(image, (largeur_max, round(image.shape[0] * echelle)))
        images.append(image)
    cap.release()
    return BoucleDemo(images, fps)
