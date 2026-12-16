"""ACQ-01 : sources fichier et RTSP, reconnexion automatique."""

import cv2
import numpy as np
import pytest

from acquisition.errors import SourceError
from acquisition.sources import FileSource, RtspSource


def _ecrire_video(chemin, n=5):
    ecrivain = cv2.VideoWriter(str(chemin), cv2.VideoWriter_fourcc(*"MJPG"), 10, (64, 48))
    for i in range(n):
        ecrivain.write(np.full((48, 64, 3), i * 40, np.uint8))
    ecrivain.release()


def test_fichier_lit_toutes_les_images_puis_none(tmp_path):
    video = tmp_path / "v.avi"
    _ecrire_video(video, 5)
    source = FileSource(video)
    images = []
    while (f := source.read()) is not None:
        images.append(f)
    assert [f.index for f in images] == [0, 1, 2, 3, 4]
    assert images[0].image.shape == (48, 64, 3)
    source.close()


def test_fichier_desactive_le_pan_tilt(tmp_path):
    video = tmp_path / "v.avi"
    _ecrire_video(video)
    assert FileSource(video).supports_ptz is False


def test_fichier_introuvable_leve_une_erreur(tmp_path):
    with pytest.raises(SourceError):
        FileSource(tmp_path / "absent.avi")


class _FausseCapture:
    def __init__(self, resultats):
        self._resultats = list(resultats)
        self.liberee = False

    def isOpened(self):  # noqa: N802 - API OpenCV
        return True

    def read(self):
        if not self._resultats:
            return False, None
        ok = self._resultats.pop(0)
        return (True, np.zeros((4, 4, 3), np.uint8)) if ok else (False, None)

    def release(self):
        self.liberee = True


def test_rtsp_se_reconnecte_apres_une_coupure():
    captures = [_FausseCapture([True, False]), _FausseCapture([True])]
    pauses = []
    source = RtspSource("rtsp://127.0.0.1/x", capture_factory=lambda url: captures.pop(0),
                        sleep=pauses.append, reconnect_delay=0.5)
    assert source.read() is not None  # image 0
    assert source.read() is None      # coupure : libère et attend
    assert pauses == [0.5]
    assert source.read() is not None  # nouvelle capture
    assert source.supports_ptz is True


def test_rtsp_numerotation_continue_apres_reconnexion():
    captures = [_FausseCapture([True, False]), _FausseCapture([True])]
    source = RtspSource("rtsp://x", capture_factory=lambda u: captures.pop(0), sleep=lambda s: None)
    indices = [f.index for f in (source.read(), source.read(), source.read()) if f]
    assert indices == [0, 1]


def test_rtsp_url_avec_identifiants_n_apparait_pas_dans_la_representation():
    source = RtspSource("rtsp://user:secret@10.0.0.2:554/live/ch0",
                        capture_factory=lambda u: _FausseCapture([]), sleep=lambda s: None)
    assert "secret" not in repr(source)


def test_rtsp_horodatage_en_temps_utc_et_non_monotone():
    import time
    source = RtspSource("rtsp://x", capture_factory=lambda u: _FausseCapture([True]), sleep=lambda s: None)
    avant = time.time()
    frame = source.read()
    assert avant <= frame.timestamp <= time.time()
