"""ACQ-03 : recadrage sur la zone du signeur (tête, buste, mains) au format portrait 9:16."""

from dataclasses import dataclass, field

from .errors import FrameError

RATIO_PORTRAIT = 9 / 16
PART_HAUTE = 0.6  # part haute d'une personne entière : tête, buste, mains
MARGE = 1.15      # marge autour de la zone du signeur


@dataclass(frozen=True)
class Box:
    """Zone rectangulaire (x, y, largeur, hauteur en pixels) autour du signeur."""
    x: int
    y: int
    w: int
    h: int
    tete_hors_champ: bool = False  # seul le bas du corps est visible : la tête est sortie par le haut
    maintenue: bool = field(default=False, compare=False)  # boîte gardée par le lissage : position d'avant la perte


def upper_body(person: Box, ratio: float = PART_HAUTE) -> Box:
    """Zone tête, buste et mains d'une personne détectée en entier."""
    return Box(person.x, person.y, person.w, round(person.h * ratio))


def signer_crop(zone: Box, frame_w: int, frame_h: int) -> Box:
    """Recadrage 9:16 contenant la zone du signeur avec une marge, borné à l'image."""
    if zone.w <= 0 or zone.h <= 0 or frame_w <= 0 or frame_h <= 0:
        raise FrameError(f"boîte invalide : {zone}")
    cx, cy = zone.x + zone.w / 2, zone.y + zone.h / 2
    h = max(zone.h * MARGE, zone.w * MARGE / RATIO_PORTRAIT)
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
