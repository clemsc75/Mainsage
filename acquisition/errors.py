"""Erreurs typées du bloc d'acquisition."""


class AcquisitionError(Exception):
    """Erreur de base du bloc d'acquisition."""


class ConfigError(AcquisitionError):
    """Réglage invalide (seuil, gains, variable d'environnement)."""


class FrameError(AcquisitionError):
    """Image ou boîte inutilisable."""


class SourceError(AcquisitionError):
    """Source vidéo introuvable ou illisible."""


class PtzError(AcquisitionError):
    """Commande pan/tilt invalide ou refusée par la caméra."""


class SendError(AcquisitionError):
    """Image non transmise au moteur."""
