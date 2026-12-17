"""Erreurs métier du backend ; l'API les traduit en codes HTTP."""


class BackendError(Exception):
    """Base des erreurs du backend."""


class NotFoundError(BackendError):
    """Ressource inconnue (session, par exemple)."""


class UploadError(BackendError):
    """Fichier vidéo refusé (extension ou taille) ; `status` est le code HTTP à renvoyer."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status
