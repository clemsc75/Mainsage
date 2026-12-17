"""Modèle GRU (PyTorch) sur des séquences de points clés."""
from __future__ import annotations

from pathlib import Path

import torch
from torch import nn

from .vocabulaire import Vocabulaire


class ModeleGRU(nn.Module):
    def __init__(self, dim_entree: int, nb_classes: int, hidden: int = 128, couches: int = 2, dropout: float = 0.3):
        super().__init__()
        self.config = dict(dim_entree=dim_entree, nb_classes=nb_classes, hidden=hidden, couches=couches, dropout=dropout)
        self.gru = nn.GRU(dim_entree, hidden, couches, batch_first=True, dropout=dropout if couches > 1 else 0.0)
        self.tete = nn.Sequential(nn.Dropout(dropout), nn.Linear(hidden, nb_classes))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        sortie, _ = self.gru(x)
        return self.tete(sortie[:, -1, :])


def sauvegarder_modele(modele: ModeleGRU, vocabulaire: Vocabulaire, longueur: int, chemin: Path | str, version: str) -> None:
    Path(chemin).parent.mkdir(parents=True, exist_ok=True)
    torch.save(
        {
            "etat": modele.state_dict(),
            "config": modele.config,
            "signes": list(vocabulaire.signes),
            "longueur": longueur,
            "version": version,
        },
        chemin,
    )


def charger_modele(chemin: Path | str) -> tuple[ModeleGRU, Vocabulaire, int, str]:
    d = torch.load(chemin, map_location="cpu", weights_only=True)
    modele = ModeleGRU(**d["config"])
    modele.load_state_dict(d["etat"])
    modele.eval()
    return modele, Vocabulaire(tuple(d["signes"])), d["longueur"], d["version"]
