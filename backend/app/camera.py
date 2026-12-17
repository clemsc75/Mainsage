"""État de la caméra : MediaMTX sait si le flux de la caméra est publié (WEB-04)."""
import logging
import time

import httpx

log = logging.getLogger("mainsage.camera")


class MediaMtxProbe:
    """Appelable sans argument qui renvoie True si le flux est prêt. Résultat gardé `ttl_s` secondes."""

    def __init__(self, api_url: str, path: str, client: httpx.Client | None = None, ttl_s: float = 3.0,
                 timeout_s: float = 1.0):
        self._url = f"{api_url.rstrip('/')}/v3/paths/get/{path}"
        self._client = client or httpx.Client(timeout=timeout_s)
        self._ttl = ttl_s
        self._cached: tuple[float, bool] | None = None

    def __call__(self) -> bool:
        now = time.monotonic()
        if self._cached and now - self._cached[0] < self._ttl:
            return self._cached[1]
        up = self._query()
        self._cached = (now, up)
        return up

    def _query(self) -> bool:
        try:
            r = self._client.get(self._url)
        except httpx.HTTPError as exc:
            log.warning("MediaMTX injoignable : %s", exc)
            return False
        if r.status_code != 200:
            return False
        try:
            return bool(r.json().get("ready"))
        except ValueError:
            log.warning("Réponse MediaMTX illisible")
            return False
