"""Consignes de variation données au signeur : on veut des exemples variés pour que le réseau généralise."""
from __future__ import annotations

from dataclasses import dataclass

from ..errors import ConfigurationError


@dataclass(frozen=True)
class Consigne:
    """Façon de signer à demander au signeur : code stable (stocké) et texte affiché."""
    code: str  # stocké dans meta.jsonl, stable
    texte: str  # affiché au signeur, « {signe} » est remplacé par le mot


_MODELES = (
    ("lent", "Fais « {signe} » lentement, bien articulé, correctement"),
    ("normal", "Fais « {signe} » à vitesse normale, comme en conversation"),
    ("rapide", "Fais « {signe} » rapidement"),
    ("ample", "Fais « {signe} » en grand, avec des gestes amples"),
    ("discret", "Fais « {signe} » petit, gestes retenus"),
    ("fluide", "Fais « {signe} » naturellement, comme au milieu d'une phrase"),
    ("gauche", "Fais « {signe} » en te décalant un peu à gauche"),
    ("droite", "Fais « {signe} » en te décalant un peu à droite"),
    ("loin", "Fais « {signe} » en reculant d'un pas"),
    ("pres", "Fais « {signe} » en t'approchant d'un pas"),
    ("detendu", "Fais « {signe} » de façon détendue, un peu fatiguée"),
    ("expressif", "Fais « {signe} » avec une expression du visage marquée"),
)

CONSIGNES: tuple[Consigne, ...] = tuple(Consigne(c, t) for c, t in _MODELES)


def plan_consignes(signe: str, deja: int, cible: int) -> list[Consigne]:
    """Consignes restantes pour atteindre `cible` exemples, en reprenant après les `deja` premiers."""
    if cible < 0 or deja < 0:
        raise ConfigurationError("Le nombre d'exemples ne peut pas être négatif.")
    return [
        Consigne(CONSIGNES[i % len(CONSIGNES)].code, CONSIGNES[i % len(CONSIGNES)].texte.format(signe=signe))
        for i in range(deja, cible)
    ]
