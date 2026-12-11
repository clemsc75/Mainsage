"""ACQ-03 : recadrage sur le signeur (buste, tête, mains) au format portrait 9:16."""

from dataclasses import dataclass

from .errors import FrameError

RATIO_PORTRAIT = 9 / 16
PART_HAUTE = 0.6      # part de la hauteur de la personne gardée : tête, buste, mains
ELARGISSEMENT = 1.6   # les bras et les mains dépassent de la largeur détectée
MARGE_VERTICALE = 1.1


@dataclass(frozen=True)
class Box:
    x: int
    y: int
    w: int
    h: int


def signer_crop(person: Box, frame_w: int, frame_h: int) -> Box:
    if person.w <= 0 or person.h <= 0 or frame_w <= 0 or frame_h <= 0:
        raise FrameError(f"boîte invalide : {person}")
    haut_h = person.h * PART_HAUTE * MARGE_VERTICALE
    haut_w = person.w * ELARGISSEMENT
    cx = person.x + person.w / 2
    cy = person.y + haut_h / 2
    h = max(haut_h, haut_w / RATIO_PORTRAIT)
    h = min(h, frame_h, frame_w / RATIO_PORTRAIT)
    w = h * RATIO_PORTRAIT
    x = min(max(cx - w / 2, 0), frame_w - w)
    y = min(max(cy - h / 2, 0), frame_h - h)
    return Box(round(x), round(y), round(w), round(h))


def center_offset(person: Box, frame_w: int, frame_h: int) -> tuple[float, float]:
    """Écart du centre du signeur au centre de l'image, normalisé et borné à [-1, 1]."""
    ex = (person.x + person.w / 2 - frame_w / 2) / (frame_w / 2)
    ey = (person.y + person.h / 2 - frame_h / 2) / (frame_h / 2)
    return max(-1.0, min(1.0, ex)), max(-1.0, min(1.0, ey))
