"""Logs centralisés de Mainsage : `configurer("<source>")` au démarrage de chaque programme."""
from .journal import configurer, dossier_logs, masquer

__all__ = ["configurer", "dossier_logs", "masquer"]
