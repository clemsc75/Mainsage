"""MOT-03 / MOT-04 : prédiction d'un segment (top 1 + alternatives), seuil de confiance, message JSON.

Le message suit le format du cahier des charges (moteur -> backend), validé par Pydantic.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

import numpy as np
import torch
from pydantic import BaseModel, Field

from .dataset import preparer
from .errors import ConfigurationError
from .vocabulaire import Vocabulaire

NON_RECONNU = "signe non reconnu"
NB_ALTERNATIVES = 3


class Proposition(BaseModel):
    """Un signe proposé avec sa probabilité."""
    label: str
    p: float = Field(ge=0.0, le=1.0)


class MessageMoteur(BaseModel):
    """Message JSON envoyé au backend : session, horodatages, images de début et de fin, signe retenu et alternatives."""
    session_id: str
    timestamp: str
    frame_timestamp: str | None = None  # horodatage de l'image où le signe se termine (synchro vidéo)
    start_frame: int = Field(ge=0)
    end_frame: int = Field(ge=0)
    top: Proposition
    alternatives: list[Proposition] = Field(min_length=NB_ALTERNATIVES)
    model_version: str


@dataclass(frozen=True)
class Resultat:
    """Résultat d'une reconnaissance : meilleur signe et alternatives."""
    top: Proposition
    alternatives: list[Proposition]


class Reconnaisseur:
    """Applique le modèle GRU à un segment de points clés et renvoie le signe le plus probable avec ses alternatives."""
    def __init__(self, modele: torch.nn.Module, vocabulaire: Vocabulaire, longueur: int, version: str, seuil: float = 0.5):
        if len(vocabulaire) < NB_ALTERNATIVES + 1:
            raise ConfigurationError(
                f"Il faut au moins {NB_ALTERNATIVES + 1} signes pour renvoyer {NB_ALTERNATIVES} alternatives."
            )
        self.modele, self.vocabulaire = modele.eval(), vocabulaire
        self.longueur, self.version, self.seuil = longueur, version, seuil

    @torch.no_grad()
    def predire(self, points: np.ndarray) -> Resultat:
        """`points` : séquence brute (images, 1662) d'un geste."""
        x = torch.from_numpy(preparer(points, self.longueur))[None]
        probas = torch.softmax(self.modele(x)[0], dim=0)
        p, idx = probas.topk(NB_ALTERNATIVES + 1)
        propositions = [Proposition(label=self.vocabulaire.etiquette(int(i)), p=float(v)) for v, i in zip(p, idx)]
        top, alternatives = propositions[0], propositions[1:]
        if top.p < self.seuil:
            # MOT-04 : sous le seuil, on n'affiche pas un mot probablement faux ; les candidats restent visibles.
            return Resultat(Proposition(label=NON_RECONNU, p=top.p), propositions[:NB_ALTERNATIVES])
        return Resultat(top, alternatives)


def _iso(t: datetime) -> str:
    return t.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def construire_message(
    resultat: Resultat, session_id: str, premiere_image: int, derniere_image: int, version: str,
    horodatage_image: float | None = None,
) -> MessageMoteur:
    """Assemble le message JSON du moteur à partir d'un résultat et des numéros d'images."""
    maintenant = _iso(datetime.now(timezone.utc))
    return MessageMoteur(
        session_id=session_id,
        timestamp=maintenant,
        frame_timestamp=None if horodatage_image is None else _iso(datetime.fromtimestamp(horodatage_image, timezone.utc)),
        start_frame=premiere_image,
        end_frame=derniere_image,
        top=resultat.top,
        alternatives=resultat.alternatives,
        model_version=version,
    )
