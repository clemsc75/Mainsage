"""Moteur de bout en bout : image -> points clés -> segmentation -> reconnaissance -> message."""
import numpy as np
import pytest

torch = pytest.importorskip("torch")

from lsf_engine.inference import Reconnaisseur  # noqa: E402
from lsf_engine.moteur import Moteur  # noqa: E402
from lsf_engine.vocabulaire import Vocabulaire  # noqa: E402
from lsf_engine.debug.publieur import PublieurDebug  # noqa: E402
from tests.test_inference import ModeleFixe  # noqa: E402
from tests.test_segmentation import image  # noqa: E402

VOCAB = Vocabulaire(("bonjour", "merci", "oui", "non", "pardon"))


class ExtracteurScenario:
    """Rend, image après image, les vecteurs d'un scénario préparé ('X' mains levées, '.' repos)."""

    def __init__(self, scenario):
        self.vecteurs = [image(0.35 if c == "X" else 0.9) for c in scenario]
        self.i = 0

    def points(self, image_bgr):
        v = self.vecteurs[self.i]
        self.i += 1
        return v


def moteur(scenario, publieur=None):
    reco = Reconnaisseur(ModeleFixe([5.0, 3.0, 2.0, 1.0, 0.0]), VOCAB, 16, "0.3.0", seuil=0.5)
    return Moteur(ExtracteurScenario(scenario), reco, session_id="t", publieur=publieur or PublieurDebug(None))


def jouer(m, n):
    sortie = []
    for k in range(n):
        r = m.traiter_image(k, np.zeros((48, 64, 3), np.uint8))
        if r:
            sortie.append(r)
    fin = m.terminer()
    if fin:
        sortie.append(fin)
    return sortie


def test_un_geste_donne_un_message():
    scenario = "..." + "X" * 18 + "." * 12
    (msg,) = jouer(moteur(scenario), len(scenario))
    assert msg.top.label == "bonjour" and msg.session_id == "t"
    assert msg.start_frame == 3 and msg.end_frame == 20


def test_aucun_geste_aucun_message():
    scenario = "." * 30
    assert jouer(moteur(scenario), 30) == []


def test_geste_en_cours_a_la_fin_est_rendu_par_terminer():
    scenario = "..." + "X" * 18
    assert len(jouer(moteur(scenario), len(scenario))) == 1


def test_le_message_porte_l_horodatage_de_l_image_ou_le_geste_se_termine():
    scenario = "..." + "X" * 18 + "." * 12
    m = moteur(scenario)
    sortie = []
    for k in range(len(scenario)):
        r = m.traiter_image(k, np.zeros((48, 64, 3), np.uint8), horodatage=1_000.0 + k * 0.1)
        if r:
            sortie.append(r)
    (msg,) = sortie
    # fin du geste = image 20 -> 1002.0 s après l'époque Unix
    assert msg.frame_timestamp == "1970-01-01T00:16:42.000Z"


def test_sans_horodatage_le_champ_est_absent_du_json():
    scenario = "..." + "X" * 18 + "." * 12
    (msg,) = jouer(moteur(scenario), len(scenario))
    assert msg.frame_timestamp is None
    assert "frame_timestamp" not in msg.model_dump_json(exclude_none=True)


def test_un_echec_d_envoi_au_backend_n_arrete_pas_le_moteur(capsys):
    from lsf_engine.errors import PublicationError
    from lsf_engine.moteur import _Sortie

    class Refus:
        def publier(self, texte):
            raise PublicationError("backend injoignable")

    scenario = "..." + "X" * 18 + "." * 12
    (msg,) = jouer(moteur(scenario), len(scenario))
    _Sortie(Refus()).emettre(msg)  # ne lève pas
    assert '"top"' in capsys.readouterr().out


def test_le_cadre_portrait_ne_garde_pas_un_geste_ouvert_mains_baissees():
    """Cadre 608x1080, poignets à y=0,78 : au repos. Avant correction, la limite tombait sous l'image."""
    from tests.test_segmentation import image_portrait

    class Fixe:
        def points(self, image_bgr):
            return image_portrait(0.78)

    reco = Reconnaisseur(ModeleFixe([5.0, 3.0, 2.0, 1.0, 0.0]), VOCAB, 16, "0.3.0", seuil=0.5)
    m = Moteur(Fixe(), reco, session_id="t", publieur=PublieurDebug(None))
    for k in range(10):
        m.traiter_image(k, np.zeros((1080, 608, 3), np.uint8))
    assert not m.segmenteur.en_geste
