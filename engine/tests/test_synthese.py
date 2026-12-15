"""Signeurs synthétiques : génération sur les points clés, marquage, garde-fous."""
import json
from dataclasses import replace

import numpy as np
import pytest

from lsf_engine import entrainement, synthese
from lsf_engine.dataset import (
    Exemple,
    charger_exemples,
    choisir_clips_test,
    est_signeur_synthetique,
    separer,
)
from lsf_engine.errors import ConfigurationError
from lsf_engine.keypoints import DIM_IMAGE, DIM_MAIN, DIM_POSE
from lsf_engine.modele import ModeleGRU
from lsf_engine.pretraitement import DIM_REDUITE
from lsf_engine.vocabulaire import Vocabulaire

T = 30
MAIN_G = slice(DIM_POSE, DIM_POSE + DIM_MAIN)
MAIN_D = slice(DIM_POSE + DIM_MAIN, DIM_POSE + 2 * DIM_MAIN)


def brut(graine=0, main_gauche=True, main_droite=True):
    rng = np.random.default_rng(graine)
    seq = np.zeros((T, DIM_IMAGE), np.float32)
    pose = rng.uniform(0.2, 0.8, (T, 33, 4)).astype(np.float32)
    pose[:, 11, :3] = (0.6, 0.4, 0.0)
    pose[:, 12, :3] = (0.4, 0.4, 0.0)
    seq[:, :DIM_POSE] = pose.reshape(T, -1)
    if main_gauche:
        seq[:, MAIN_G] = rng.uniform(0.2, 0.8, (T, DIM_MAIN))
    if main_droite:
        seq[:, MAIN_D] = rng.uniform(0.2, 0.8, (T, DIM_MAIN))
    seq[:, DIM_POSE + 2 * DIM_MAIN :] = rng.uniform(0.2, 0.8, (T, DIM_IMAGE - DIM_POSE - 2 * DIM_MAIN))
    return seq


def neutre(**kw):
    return replace(synthese.Profil.neutre("synthTest"), **kw)


def ecrire_points(dossier, signes=("bonjour", "merci"), n=3):
    """Mini-jeu de points réels : n clips par signe, signeur s01."""
    dossier.mkdir(parents=True, exist_ok=True)
    lignes = []
    for i, signe in enumerate(signes):
        for j in range(1, n + 1):
            nom = f"maison__{signe}__s01_{j:03d}.npz"
            np.savez_compressed(dossier / nom, points=brut(10 * i + j))
            lignes.append({"signe": signe, "origine": "maison", "signeur": "s01", "fichier": nom})
    (dossier / "manifeste.jsonl").write_text("\n".join(json.dumps(l) for l in lignes) + "\n", encoding="utf-8")
    return lignes


def lire(dossier):
    return [json.loads(l) for l in (dossier / "manifeste.jsonl").read_text(encoding="utf-8").splitlines()]


# --- transformation d'un clip -------------------------------------------------------------


def test_transformer_garde_la_forme_des_images_et_change_la_duree_avec_la_vitesse():
    x = brut()
    rapide = synthese.transformer(x, neutre(vitesse=2.0), np.random.default_rng(0))
    lent = synthese.transformer(x, neutre(vitesse=0.5), np.random.default_rng(0))
    assert rapide.shape == (T // 2, DIM_IMAGE) and rapide.dtype == np.float32
    assert lent.shape == (T * 2, DIM_IMAGE)


def test_transformer_neutre_sans_bruit_est_l_identite():
    x = brut()
    y = synthese.transformer(x, neutre(bruit=0.0), np.random.default_rng(0))
    assert np.allclose(x, y, atol=1e-5)


def test_transformer_ne_cree_pas_de_main_absente():
    x = brut(main_gauche=False)
    y = synthese.transformer(x, synthese.tirer_profil("synth01", np.random.default_rng(1)), np.random.default_rng(2))
    assert not y[:, MAIN_G].any()
    assert y[:, MAIN_D].any()


def test_transformer_une_longueur_de_bras_plus_grande_eloigne_le_poignet_de_l_epaule():
    x = brut()
    y = synthese.transformer(x, neutre(longueur_bras=1.2, bruit=0.0), np.random.default_rng(0))
    p0 = x[:, :DIM_POSE].reshape(T, 33, 4)
    p1 = y[:, :DIM_POSE].reshape(T, 33, 4)
    d0 = p0[:, 15, :3] - p0[:, 11, :3]
    d1 = p1[:, 15, :3] - p1[:, 11, :3]
    assert np.allclose(d1, 1.2 * d0, atol=1e-4)


def test_transformer_amplitude_agrandit_les_mouvements_sans_deplacer_la_moyenne():
    x = brut()
    y = synthese.transformer(x, neutre(amplitude=1.5, bruit=0.0), np.random.default_rng(0))
    g0, g1 = x[:, MAIN_G].reshape(T, 21, 3), y[:, MAIN_G].reshape(T, 21, 3)
    assert np.allclose(g1.mean(0), g0.mean(0), atol=1e-4)
    assert np.allclose(g1.std(0), 1.5 * g0.std(0), rtol=1e-3)


def test_miroir_echange_les_mains_et_inverse_x():
    x = brut(main_gauche=False)  # seule la main droite est présente
    y = synthese.transformer(x, neutre(gaucher=True, bruit=0.0), np.random.default_rng(0))
    assert y[:, MAIN_G].any() and not y[:, MAIN_D].any()
    assert np.allclose(y[:, MAIN_G].reshape(T, 21, 3)[:, :, 0], 1 - x[:, MAIN_D].reshape(T, 21, 3)[:, :, 0], atol=1e-5)
    assert np.allclose(y[:, :DIM_POSE].reshape(T, 33, 4)[:, 11, 0], 1 - x[:, :DIM_POSE].reshape(T, 33, 4)[:, 12, 0])


def test_profils_distincts_entre_signeurs_et_reproductibles():
    a = synthese.tirer_profil("synth01", np.random.default_rng(1))
    b = synthese.tirer_profil("synth02", np.random.default_rng(2))
    assert a != b
    assert a == synthese.tirer_profil("synth01", np.random.default_rng(1))


# --- génération sur disque ----------------------------------------------------------------


def test_generer_cree_des_clips_marques_synthetiques(tmp_path):
    ecrire_points(tmp_path)
    n = synthese.generer(tmp_path, nb_signeurs=2, graine=0)
    assert n == 2 * 6
    lignes = lire(tmp_path)
    synth = [l for l in lignes if l["origine"] == "synthetique"]
    reels = [l for l in lignes if l["origine"] == "maison"]
    assert len(reels) == 6 and len(synth) == 12
    for l in synth:
        assert l["synthetique"] is True
        assert l["signeur"] in {"synth01", "synth02"}
        assert l["fichier"].startswith("synthetique__") and l["signeur"] in l["fichier"]
        assert l["source"].startswith("maison__") and l["source_signeur"] == "s01"
        assert (tmp_path / l["fichier"]).exists()
    meta = [json.loads(m) for m in (tmp_path / "meta-synthese.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(meta) == 12 and all(m["synthetique"] is True and "profil" in m and m["graine"] == 0 for m in meta)


def test_generer_est_reproductible_et_depend_de_la_graine(tmp_path):
    a, b, c = tmp_path / "a", tmp_path / "b", tmp_path / "c"
    for d in (a, b, c):
        ecrire_points(d)
    synthese.generer(a, 2, graine=5)
    synthese.generer(b, 2, graine=5)
    synthese.generer(c, 2, graine=6)
    nom = "synthetique__bonjour__synth01_001.npz"
    pa, pb, pc = (np.load(d / nom)["points"] for d in (a, b, c))
    assert np.array_equal(pa, pb) and not np.array_equal(pa, pc)


def test_generer_relance_ne_duplique_pas_et_zero_signeur_purge(tmp_path):
    ecrire_points(tmp_path)
    synthese.generer(tmp_path, 2, graine=0)
    synthese.generer(tmp_path, 3, graine=0)
    assert sum(l["origine"] == "synthetique" for l in lire(tmp_path)) == 18
    synthese.generer(tmp_path, 0, graine=0)
    assert all(l["origine"] == "maison" for l in lire(tmp_path))
    assert not list(tmp_path.glob("synthetique__*.npz"))


def test_generer_ne_part_jamais_d_un_clip_synthetique(tmp_path):
    ecrire_points(tmp_path)
    synthese.generer(tmp_path, 1, graine=0)
    synthese.generer(tmp_path, 1, graine=0)
    assert all(l["source"].startswith("maison__") for l in lire(tmp_path) if l["origine"] == "synthetique")


def test_miroir_seulement_sur_les_mots_listes(tmp_path):
    ecrire_points(tmp_path)
    synthese.generer(tmp_path, 2, graine=0)
    meta = [json.loads(m) for m in (tmp_path / "meta-synthese.jsonl").read_text(encoding="utf-8").splitlines()]
    assert not any(m["miroir"] for m in meta)
    synthese.generer(tmp_path, 2, graine=0, mots_miroir={"bonjour"})
    meta = [json.loads(m) for m in (tmp_path / "meta-synthese.jsonl").read_text(encoding="utf-8").splitlines()]
    mir = {(m["signe"], m["signeur"]) for m in meta if m["miroir"]}
    assert mir == {("bonjour", "synth02")}  # un signeur sur deux est « gaucher », et seulement pour ce mot


def test_main_ligne_de_commande(tmp_path):
    ecrire_points(tmp_path)
    assert synthese.main(["--points", str(tmp_path), "--signeurs", "2", "--graine", "3"]) == 0
    assert sum(l["origine"] == "synthetique" for l in lire(tmp_path)) == 12


def test_main_refuse_un_dossier_sans_manifeste(tmp_path):
    assert synthese.main(["--points", str(tmp_path), "--signeurs", "1"]) == 1


# --- garde-fous : jamais de synthétique dans le test --------------------------------------


def ex(signeur, classe=0, fichier="f", synthetique=False, source="", source_signeur=""):
    return Exemple(np.zeros((4, DIM_REDUITE), np.float32), classe, "x", signeur, fichier, synthetique, source, source_signeur)


def test_charger_exemples_lit_le_marquage(tmp_path):
    ecrire_points(tmp_path, signes=("bonjour",))
    synthese.generer(tmp_path, 1, graine=0)
    vocab = Vocabulaire(("bonjour", "merci"))
    exemples = charger_exemples(tmp_path, vocab, 8)
    assert sum(e.synthetique for e in exemples) == 3 and sum(not e.synthetique for e in exemples) == 3
    s = next(e for e in exemples if e.synthetique)
    assert s.signeur == "synth01" and s.source.startswith("maison__") and s.source_signeur == "s01"


def test_separer_refuse_un_signeur_synthetique_dans_le_test():
    assert est_signeur_synthetique("synth01") and not est_signeur_synthetique("s01")
    with pytest.raises(ConfigurationError, match="synthétique"):
        separer([ex("s01"), ex("synth01", synthetique=True)], {"synth01"})


def test_separer_retire_de_l_entrainement_les_synthetiques_issus_du_test():
    exemples = [
        ex("s01", fichier="a"),
        ex("s02", fichier="b"),
        ex("synth01", synthetique=True, source="a", source_signeur="s01"),
        ex("synth01", synthetique=True, source="b", source_signeur="s02"),
    ]
    train, test = separer(exemples, {"s02"})
    assert [e.fichier for e in test] == ["b"]
    assert [e.source for e in train if e.synthetique] == ["a"]
    train, test = separer(exemples, set(), clips_test=frozenset({"a"}))
    assert [e.fichier for e in test] == ["a"]
    assert [e.source for e in train if e.synthetique] == ["b"]
    assert not any(e.synthetique for e in test)


def test_choisir_clips_test_prend_les_derniers_clips_reels_de_chaque_mot():
    exemples = [ex("s01", 0, f"bonjour_{i}") for i in range(3)] + [ex("s01", 1, f"merci_{i}") for i in range(3)]
    exemples.append(ex("synth01", 0, "synth_0", synthetique=True, source="bonjour_0"))
    assert choisir_clips_test(exemples, 1) == frozenset({"bonjour_2", "merci_2"})


def test_choisir_clips_test_refuse_de_vider_l_entrainement():
    with pytest.raises(ConfigurationError):
        choisir_clips_test([ex("s01", 0, "a"), ex("s01", 0, "b")], 2)


def test_evaluer_refuse_du_synthetique():
    modele = ModeleGRU(DIM_REDUITE, 2, hidden=8)
    with pytest.raises(ConfigurationError, match="synthétique"):
        entrainement.evaluer(modele, [ex("s01"), ex("synth01", synthetique=True)])


# --- vocabulaire restreint et validation croisée par signeur -------------------------------


def test_generer_ne_part_que_des_signes_demandes(tmp_path):
    ecrire_points(tmp_path)  # bonjour et merci
    n = synthese.generer(tmp_path, 2, graine=0, signes={"merci"})
    assert n == 2 * 3
    assert {l["signe"] for l in lire(tmp_path) if l["origine"] == "synthetique"} == {"merci"}


def test_main_limite_la_generation_au_vocabulaire(tmp_path):
    ecrire_points(tmp_path)
    voc = tmp_path / "vocabulaire.json"
    voc.write_text(json.dumps({"signes": ["bonjour"]}), encoding="utf-8")
    assert synthese.main(["--points", str(tmp_path), "--signeurs", "1", "--vocabulaire", str(voc)]) == 0
    assert {l["signe"] for l in lire(tmp_path) if l["origine"] == "synthetique"} == {"bonjour"}


def jeu_trois_signeurs():
    """bonjour : s01, s02, s03 ; merci : s01, s02. Un clip synthétique par clip réel."""
    exemples = []
    for signeur, classe in [("s01", 0), ("s02", 0), ("s03", 0), ("s01", 1), ("s02", 1)]:
        for j in range(2):
            f = f"maison__{classe}__{signeur}_{j}"
            exemples.append(ex(signeur, classe, f))
            exemples.append(ex("synth01", classe, f"synth__{f}", True, f, signeur))
    return exemples


def test_validation_croisee_teste_chaque_vrai_signeur_sur_ses_seuls_vrais_clips(monkeypatch):
    vus = []
    vrai_entrainer = entrainement.entrainer

    def espion(train, vocab, r):
        vus.append(train)
        return vrai_entrainer(train, vocab, entrainement.Reglages(epoques=1, taille_lot=8, multiplicateur_augmentation=1, hidden=8))

    monkeypatch.setattr(entrainement, "entrainer", espion)
    res = entrainement.validation_croisee(jeu_trois_signeurs(), Vocabulaire(("bonjour", "merci")), entrainement.Reglages())
    assert [f["signeur"] for f in res["folds"]] == ["s01", "s02", "s03"]
    assert [f["n"] for f in res["folds"]] == [4, 4, 2]
    assert res["n"] == 10
    for f, train in zip(res["folds"], vus):
        assert not any(e.signeur == f["signeur"] for e in train)
        assert not any(e.source_signeur == f["signeur"] for e in train)  # aucune fuite par le synthétique
        assert any(e.synthetique for e in train)
    assert 0.0 <= res["top1_moyen"] <= 1.0 and 0.0 <= res["top3_global"] <= 1.0


def test_validation_croisee_refuse_un_seul_vrai_signeur():
    with pytest.raises(ConfigurationError, match="au moins deux"):
        entrainement.validation_croisee([ex("s01", 0, "a"), ex("s01", 1, "b")], Vocabulaire(("bonjour", "merci")), entrainement.Reglages())


def test_main_validation_croisee_ecrit_les_mesures_et_le_modele_final(tmp_path):
    pts = tmp_path / "points"
    pts.mkdir()
    lignes = []
    for signeur in ("s01", "s02"):
        for i, signe in enumerate(("bonjour", "merci")):
            for j in range(2):
                nom = f"maison__{signe}__{signeur}_{j}.npz"
                np.savez_compressed(pts / nom, points=brut(100 * i + 10 * j + len(signeur) + int(signeur[-1])))
                lignes.append({"signe": signe, "origine": "maison", "signeur": signeur, "fichier": nom})
    (pts / "manifeste.jsonl").write_text("\n".join(json.dumps(l) for l in lignes) + "\n", encoding="utf-8")
    voc = tmp_path / "vocabulaire.json"
    voc.write_text(json.dumps({"signes": ["bonjour", "merci"]}), encoding="utf-8")
    synthese.generer(pts, 2, graine=0)
    sortie = tmp_path / "models" / "lsf.pt"
    code = entrainement.main(["--points", str(pts), "--vocabulaire", str(voc), "--sortie", str(sortie),
                              "--epoques", "1", "--multiplicateur", "1", "--validation-croisee"])
    assert code == 0 and sortie.exists()
    res = json.loads(sortie.with_suffix(".validation-croisee.json").read_text(encoding="utf-8"))
    assert [f["signeur"] for f in res["folds"]] == ["s01", "s02"] and res["test_reel_uniquement"] is True
    assert all(f["train_synthetique"] > 0 for f in res["folds"])
