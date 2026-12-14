"""Types d'erreurs propres au moteur : aucun `except` ne doit rester muet."""


class MoteurError(Exception):
    """Erreur de base du moteur."""


class ConfigurationError(MoteurError):
    """Fichier ou réglage de configuration absent ou invalide."""


class ConsentementError(MoteurError):
    """Enregistrement refusé : consentement écrit du signeur absent."""


class EnregistrementError(MoteurError):
    """Échec de capture ou d'écriture d'un exemple."""


class AucuneImageError(EnregistrementError):
    """La source n'a rien envoyé dans le délai : l'acquisition est lente, absente ou n'a rien retenu."""


class PublicationError(MoteurError):
    """Message impossible à envoyer au backend."""
