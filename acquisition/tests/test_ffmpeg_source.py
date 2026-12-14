"""ACQ-01 : lecture RTSP par ffmpeg (latence plus faible qu'OpenCV : ~0,7 s de moins mesuré le 2026-12-11)."""

import io

import numpy as np
import pytest

from acquisition.errors import SourceError
from acquisition.sources import FfmpegRtspSource

W, H = 8, 6
TAILLE = W * H * 3


class FauxProcessus:
    def __init__(self, images: list[bytes]):
        self.stdout = io.BytesIO(b"".join(images))
        self.tue = False

    def kill(self):
        self.tue = True

    def wait(self, timeout=None):
        return 0


def _image(valeur: int) -> bytes:
    return bytes([valeur]) * TAILLE


def _source(processus: list[FauxProcessus], pauses=None, **kw):
    lancements = []

    def lancer(commande):
        lancements.append(commande)
        return processus.pop(0)

    source = FfmpegRtspSource("rtsp://user:secret@10.0.0.2:554/live/ch0", probe=lambda url: (W, H), launcher=lancer,
                              sleep=(pauses.append if pauses is not None else (lambda s: None)), **kw)
    return source, lancements


def test_lit_des_images_de_la_bonne_taille():
    source, _ = _source([FauxProcessus([_image(10), _image(20)])])
    f0, f1 = source.read(), source.read()
    assert f0.image.shape == (H, W, 3) and f0.image[0, 0, 0] == 10
    assert (f0.index, f1.index) == (0, 1) and f1.image[0, 0, 0] == 20


def test_commande_ffmpeg_a_faible_latence_sans_dupliquer_les_images():
    source, lancements = _source([FauxProcessus([_image(1)])])
    source.read()
    cmd = lancements[0]
    assert cmd[0] == "ffmpeg" and "nobuffer" in cmd and "low_delay" in cmd
    assert "tcp" in cmd and "bgr24" in cmd
    assert "passthrough" in cmd  # pas de duplication d'images : sinon 30 i/s au lieu de 15


def test_se_reconnecte_quand_ffmpeg_s_arrete():
    pauses = []
    source, lancements = _source([FauxProcessus([_image(1)]), FauxProcessus([_image(2)])], pauses, reconnect_delay=0.5)
    assert source.read() is not None
    assert source.read() is None          # flux coupé : on relâche et on attend
    assert pauses == [0.5]
    assert source.read().image[0, 0, 0] == 2 and len(lancements) == 2


def test_numerotation_continue_apres_reconnexion():
    source, _ = _source([FauxProcessus([_image(1)]), FauxProcessus([_image(2)])])
    indices = [f.index for f in (source.read(), source.read(), source.read()) if f]
    assert indices == [0, 1]


def test_close_tue_le_processus():
    proc = FauxProcessus([_image(1)])
    source, _ = _source([proc])
    source.read()
    source.close()
    assert proc.tue


def test_le_mot_de_passe_n_apparait_pas_dans_la_representation():
    source, _ = _source([FauxProcessus([])])
    assert "secret" not in repr(source)


def test_taille_inconnue_leve_une_source_error():
    def sonde_cassee(url):
        raise SourceError("ffprobe indisponible")

    source = FfmpegRtspSource("rtsp://x", probe=sonde_cassee, launcher=lambda c: FauxProcessus([]), sleep=lambda s: None)
    with pytest.raises(SourceError):
        source.read()
