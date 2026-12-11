"""ACQ-03 : recadrage sur le signeur (buste, tête, mains), format portrait."""

import pytest

from acquisition.framing import Box, center_offset, signer_crop

LARGEUR, HAUTEUR = 1920, 1080


def _dans_image(c: Box) -> bool:
    return c.x >= 0 and c.y >= 0 and c.x + c.w <= LARGEUR and c.y + c.h <= HAUTEUR


def test_le_recadrage_est_portrait_9_16():
    c = signer_crop(Box(800, 100, 300, 800), LARGEUR, HAUTEUR)
    assert c.w / c.h == pytest.approx(9 / 16, abs=0.01)


def test_le_recadrage_contient_la_tete_et_le_haut_du_corps():
    personne = Box(800, 100, 300, 800)
    c = signer_crop(personne, LARGEUR, HAUTEUR)
    assert c.x <= personne.x and c.x + c.w >= personne.x + personne.w
    assert c.y <= personne.y and c.y + c.h >= personne.y + personne.h * 0.5


def test_le_recadrage_reste_dans_l_image_meme_au_bord():
    for personne in (Box(0, 0, 300, 800), Box(1620, 280, 300, 800), Box(800, 0, 300, 1080)):
        assert _dans_image(signer_crop(personne, LARGEUR, HAUTEUR))


def test_personne_plus_grande_que_l_image_donne_un_recadrage_valide():
    c = signer_crop(Box(0, 0, LARGEUR, HAUTEUR), LARGEUR, HAUTEUR)
    assert _dans_image(c) and c.w / c.h == pytest.approx(9 / 16, abs=0.01)


def test_boite_invalide_refusee():
    from acquisition.errors import FrameError

    with pytest.raises(FrameError):
        signer_crop(Box(0, 0, 0, 10), LARGEUR, HAUTEUR)


def test_ecart_au_centre_normalise():
    assert center_offset(Box(910, 440, 100, 200), LARGEUR, HAUTEUR) == pytest.approx((0.0, 0.0), abs=0.01)
    ex, ey = center_offset(Box(1820, 0, 100, 100), LARGEUR, HAUTEUR)
    assert ex == pytest.approx(0.95, abs=0.01)
    assert ey < 0


def test_ecart_borne_entre_moins_un_et_un():
    ex, ey = center_offset(Box(5000, 5000, 100, 100), LARGEUR, HAUTEUR)
    assert (ex, ey) == (1.0, 1.0)
