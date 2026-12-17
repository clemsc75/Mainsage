"""Envoi des messages du moteur au backend : HTTP POST, JSON (cahier des charges, § 5)."""
from __future__ import annotations

import urllib.error
import urllib.request
from urllib.parse import urlparse

from .errors import PublicationError


class PublieurBackend:
    """Envoie les messages du moteur au backend par requête HTTP POST."""
    def __init__(self, url: str, delai: float = 2.0) -> None:
        if urlparse(url).scheme not in ("http", "https"):
            raise PublicationError(f"Adresse du backend invalide (http ou https attendu) : {url!r}")
        self.url, self.delai = url, delai

    def publier(self, json_texte: str) -> None:
        """Envoie le JSON au backend ; lève PublicationError en cas d'échec."""
        requete = urllib.request.Request(
            self.url, data=json_texte.encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST"
        )
        try:
            with urllib.request.urlopen(requete, timeout=self.delai):  # noqa: S310 (schéma vérifié plus haut)
                pass
        except urllib.error.HTTPError as e:
            raise PublicationError(f"Le backend a refusé le message (HTTP {e.code}).") from e
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise PublicationError(f"Backend injoignable ({self.url}) : {e}") from e
