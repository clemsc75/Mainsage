import httpx

from app.camera import MediaMtxProbe


def probe(handler, ttl=0.0):
    return MediaMtxProbe("http://mtx:9997", "cam", client=httpx.Client(transport=httpx.MockTransport(handler)),
                         ttl_s=ttl)


def test_camera_connectee_quand_le_flux_est_pret():  # WEB-04
    assert probe(lambda r: httpx.Response(200, json={"name": "cam", "ready": True}))() is True


def test_camera_deconnectee_quand_le_flux_n_est_pas_pret():
    assert probe(lambda r: httpx.Response(200, json={"name": "cam", "ready": False}))() is False


def test_camera_deconnectee_si_flux_inconnu():
    assert probe(lambda r: httpx.Response(404, json={"error": "path not found"}))() is False


def test_camera_deconnectee_si_mediamtx_injoignable():
    def boom(request):
        raise httpx.ConnectError("refusé")
    assert probe(boom)() is False


def test_url_interrogee():
    seen = []
    probe(lambda r: seen.append(str(r.url)) or httpx.Response(200, json={"ready": True}))()
    assert seen == ["http://mtx:9997/v3/paths/get/cam"]


def test_reponse_mise_en_cache():
    n = []
    p = probe(lambda r: n.append(1) or httpx.Response(200, json={"ready": True}), ttl=60)
    p(), p(), p()
    assert len(n) == 1
