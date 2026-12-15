"""Branche les logs du moteur sur le module partagé `mainsage_logs` (à la racine du dépôt)."""
from __future__ import annotations

import logging
import sys
from pathlib import Path


def configurer_journal(source: str) -> None:
    """Logs JSON lignes dans le dossier commun ; simple console si le module partagé est absent."""
    racine_depot = str(Path(__file__).resolve().parents[2])
    if racine_depot not in sys.path:
        sys.path.append(racine_depot)
    try:
        from mainsage_logs import configurer
    except ImportError:
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
        return
    configurer(source)
