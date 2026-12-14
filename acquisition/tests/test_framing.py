"""ACQ-03 : recadrage sur la zone du signeur (tête, buste, mains), format portrait."""

import pytest

from acquisition.framing import Box, center_offset, signer_crop, upper_body

LARGEUR, HAUTEUR = 1920, 1080


def _dans_image(c: Box) -> bool:
    return c.x >= 0 and c.y >= 0 and c.x + c.w <= LARGEUR and c.y + c.h <= HAUTEUR


def _contient(c: Box, r: Box) -> bool:
    return c.x <= r.x and c.y <= r.y and c.x + c.w >= r.x + r.w and c.y + c.h >= r.y + r.h


def test_le_recadrage_est_portrait_9_16():
    c = signer_crop(Box(800, 100, 300, 500), LARGEUR, HAUTEUR)
    assert c.w / c.h == pytest.approx(9 / 16, abs=0.01)


def test_le_recadrage_contient_toute_la_zone_du_signeur():
    zone = Box(800, 100, 300, 500)
    assert _contient(signer_crop(zone, LARGEUR, HAUTEUR), zone)


def test_le_recadrage_reste_dans_l_image_et_contient_la_zone_meme_au_bord():
    for zone in (Box(0, 0, 300, 500), Box(1620, 580, 300, 500), Box(800, 0, 300, 400)):
        c = signer_crop(zone, LARGEUR, HAUTEUR)
        assert _dans_image(c) and _contient(c, zone)


def test_zone_plus_grande_que_l_image_donne_un_recadrage_valide():
    c = signer_crop(Box(0, 0, LARGEUR, HAUTEUR), LARGEUR, HAUTEUR)
    assert _dans_image(c) and c.w / c.h == pytest.approx(9 / 16, abs=0.01)


def test_boite_invalide_refusee():
    from acquisition.errors import FrameError

    with pytest.raises(FrameError):
        signer_crop(Box(0, 0, 0, 10), LARGEUR, HAUTEUR)


def test_haut_du_corps_garde_la_partie_haute_d_une_personne_entiere():
    assert upper_body(Box(100, 200, 300, 1000)) == Box(100, 200, 300, 600)


def test_ecart_au_centre_normalise():
    assert center_offset(Box(910, 440, 100, 200), LARGEUR, HAUTEUR) == pytest.approx((0.0, 0.0), abs=0.01)
    ex, ey = center_offset(Box(1820, 0, 100, 100), LARGEUR, HAUTEUR)
    assert ex == pytest.approx(0.95, abs=0.01)
    assert ey < 0


def test_ecart_borne_entre_moins_un_et_un():
    ex, ey = center_offset(Box(5000, 5000, 100, 100), LARGEUR, HAUTEUR)
    assert (ex, ey) == (1.0, 1.0)
