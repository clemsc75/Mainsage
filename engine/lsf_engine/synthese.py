"""Signeurs synthétiques : complète un jeu trop pauvre en signeurs, à partir de vrais enregistrements.

LIMITE ASSUMÉE : ces signeurs ne sont pas des personnes. Ce sont des clips réels (points clés
MediaPipe, pas les vidéos) déformés par un profil fictif : proportions du corps, taille des mains,
amplitude et vitesse des gestes, échelle, position, inclinaison et bruit. Ils servent uniquement à
l'ENTRAÎNEMENT. L'évaluation top 1 / top 3 se fait toujours sur de vrais enregistrements
(voir `dataset.separer` et `entrainement.evaluer`, qui refusent le synthétique).

    python -m lsf_engine.synthese --points data/points --signeurs 40 --graine 0

Sorties dans le dossier des points : `synthetique__<signe>__synthNN_MMM.npz`, lignes du
`manifeste.jsonl` marquées `origine: "synthetique"`, `synthetique: true`, et `meta-synthese.jsonl`
(profil, graine, clip source). Relancer la commande remplace les clips synthétiques précédents ;
`--signeurs 0` les supprime.

Miroir : désactivé. Un signe en miroir peut changer de sens en LSF ; il n'est appliqué qu'aux mots
cités dans `--miroir-mots`, et seulement pour un signeur « gaucher » sur deux.
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import numpy as np

from .enregistrement.session import nom_de_dossier
from .errors import ConfigurationError, MoteurError
from .journal import configurer_journal
from .keypoints import DIM_MAIN, DIM_POSE, N_MAIN, N_POSE, N_VISAGE
from .vocabulaire import Vocabulaire

log = logging.getLogger(__name__)

ORIGINE = "synthetique"
PREFIXE_SIGNEUR = "synth"
FICHIER_META = "meta-synthese.jsonl"
VERSION_SYNTHESE = 1

_BRAS_G, _BRAS_D = (13, 15, 17, 19, 21), (14, 16, 18, 20, 22)
_COTES = ((11, _BRAS_G, 0), (12, _BRAS_D, 1))  # (épaule, chaîne du bras, main : 0 gauche / 1 droite)
# Paires gauche / droite du visage utiles au signe (voir pretraitement.VISAGE_UTILE).
_PAIRES_VISAGE = (
    (61, 291), (185, 409), (40, 270), (39, 269), (37, 267), (146, 375), (91, 321), (181, 405), (84, 314),
    (33, 263), (133, 362), (159, 386), (145, 374),
    (70, 300), (63, 293), (105, 334), (66, 296), (107, 336),
)


def _permutation(n: int, paires) -> list[int]:
    p = list(range(n))
    for a, b in paires:
        p[a], p[b] = b, a
    return p


_PERM_POSE = _permutation(N_POSE, [(1, 4), (2, 5), (3, 6)] + [(i, i + 1) for i in range(7, 32, 2)])
_PERM_VISAGE = _permutation(N_VISAGE, _PAIRES_VISAGE)


@dataclass(frozen=True)
class Profil:
    """Un signeur fictif. Les facteurs valent 1 pour un signeur « neutre »."""

    code: str
    largeur_epaules: float = 1.0
    longueur_bras: float = 1.0
    taille_mains: float = 1.0
    echelle: float = 1.0
    decalage: tuple[float, float] = (0.0, 0.0)
    inclinaison: float = 0.0  # radians
    vitesse: float = 1.0  # > 1 : geste plus rapide (clip plus court)
    amplitude: float = 1.0
    bruit: float = 0.0  # écart-type, en unités d'image
    gaucher: bool = False

    @staticmethod
    def neutre(code: str) -> "Profil":
        """Profil sans déformation, pour un signeur réel."""
        return Profil(code)


def tirer_profil(code: str, rng: np.random.Generator, gaucher: bool = False) -> Profil:
    """Tire au hasard un profil de signeur synthétique (proportions, amplitude, vitesse, bruit)."""
    u = rng.uniform
    return Profil(
        code=code,
        largeur_epaules=float(u(0.85, 1.2)),
        longueur_bras=float(u(0.88, 1.15)),
        taille_mains=float(u(0.85, 1.2)),
        echelle=float(u(0.8, 1.25)),
        decalage=(float(u(-0.1, 0.1)), float(u(-0.1, 0.1))),
        inclinaison=float(u(-0.08, 0.08)),
        vitesse=float(u(0.8, 1.25)),
        amplitude=float(u(0.85, 1.15)),
        bruit=float(u(0.002, 0.006)),
        gaucher=gaucher,
    )


def _parties(seq: np.ndarray):
    t = seq.shape[0]
    pose = seq[:, :DIM_POSE].reshape(t, N_POSE, 4).copy()
    g = seq[:, DIM_POSE : DIM_POSE + DIM_MAIN].reshape(t, N_MAIN, 3).copy()
    d = seq[:, DIM_POSE + DIM_MAIN : DIM_POSE + 2 * DIM_MAIN].reshape(t, N_MAIN, 3).copy()
    v = seq[:, DIM_POSE + 2 * DIM_MAIN :].reshape(t, N_VISAGE, 3).copy()
    return pose, g, d, v


def _absents(parties) -> list[np.ndarray]:
    pose, g, d, v = parties
    return [~pose[:, :, :3].any(axis=2), ~g.any(axis=2), ~d.any(axis=2), ~v.any(axis=2)]


def _miroir(parties):
    """x -> 1 - x (points présents), échange gauche / droite. Les zéros (absents) restent des zéros."""
    pose, g, d, v = parties
    for a in (pose, g, d, v):
        present = a[:, :, :3].any(axis=2)
        a[:, :, 0] = np.where(present, 1.0 - a[:, :, 0], 0.0)
    return pose[:, _PERM_POSE], d, g, v[:, _PERM_VISAGE]


def _amplifier(x: np.ndarray, absent: np.ndarray, facteur: float) -> np.ndarray:
    """Agrandit le mouvement de chaque point autour de sa position moyenne (sur les images présentes)."""
    w = (~absent)[..., None]
    moyenne = (x * w).sum(axis=0) / np.maximum(w.sum(axis=0), 1)
    return moyenne + facteur * (x - moyenne)


def _etirer(a: np.ndarray, bas: np.ndarray, haut: np.ndarray, w: np.ndarray) -> np.ndarray:
    ww = w.reshape((-1,) + (1,) * (a.ndim - 1))
    return a[bas] * (1 - ww) + a[haut] * ww


def transformer(seq: np.ndarray, profil: Profil, rng: np.random.Generator) -> np.ndarray:
    """Clip réel (T, 1662) -> clip du signeur fictif (T', 1662). Les points absents restent absents."""
    parties = _parties(np.asarray(seq, np.float32))
    if profil.gaucher:
        parties = _miroir(parties)
    pose, g, d, v = parties
    ab_pose, ab_g, ab_d, ab_v = _absents(parties)
    mains = (g, d)
    ab_mains = (ab_g, ab_d)

    p = pose[:, :, :3]  # vue : les modifications se répercutent sur `pose`
    c = ((p[:, 11] + p[:, 12]) / 2).astype(np.float32)
    for a in (p, g, d, v):
        a -= c[:, None, :]

    # Amplitude des gestes (autour de la position moyenne), puis longueur des bras et taille des mains.
    for epaule, chaine, cote in _COTES:
        idx = list(chaine)
        p[:, idx] = _amplifier(p[:, idx], ab_pose[:, idx], profil.amplitude)
        mains[cote][:] = _amplifier(mains[cote], ab_mains[cote], profil.amplitude)
        ancre_ancienne = p[:, epaule].copy()
        ancre = ancre_ancienne * np.array([profil.largeur_epaules, 1, 1], np.float32)
        p[:, idx] = ancre[:, None] + profil.longueur_bras * (p[:, idx] - ancre_ancienne[:, None])
        m = mains[cote]
        m[:] = ancre[:, None] + profil.longueur_bras * (m - ancre_ancienne[:, None])
        m[:] = m[:, :1] + profil.taille_mains * (m - m[:, :1])
    p[:, [11, 12, 23, 24], 0] *= profil.largeur_epaules

    # Inclinaison, échelle et position dans l'image.
    cos, sin = np.cos(profil.inclinaison), np.sin(profil.inclinaison)
    decalage = np.array([*profil.decalage, 0.0], np.float32)
    for a in (p, g, d, v):
        x, y = a[:, :, 0].copy(), a[:, :, 1].copy()
        a[:, :, 0], a[:, :, 1] = x * cos - y * sin, x * sin + y * cos
        a *= profil.echelle
        a += c[:, None, :] + decalage

    # Vitesse : ré-échantillonnage temporel (clip plus court si plus rapide).
    t = seq.shape[0]
    t_new = max(2, int(round(t / profil.vitesse)))
    src = np.linspace(0, t - 1, t_new)
    bas = np.floor(src).astype(int)
    haut = np.minimum(bas + 1, t - 1)
    w = (src - bas).astype(np.float32)
    pose, g, d, v = (_etirer(a, bas, haut, w) for a in (pose, g, d, v))
    ab_pose, ab_g, ab_d, ab_v = ((a[bas] | a[haut]) for a in (ab_pose, ab_g, ab_d, ab_v))

    # Bruit de détection ; rares images où une main n'est pas détectée.
    if profil.bruit > 0:
        for a in (pose[:, :, :3], g, d, v):
            a += rng.normal(scale=profil.bruit, size=a.shape).astype(np.float32)
        perdues = rng.random(t_new) < 0.02
        ab_g[perdues] = True
        ab_d[perdues] = True

    for a, ab in ((pose, ab_pose), (g, ab_g), (d, ab_d), (v, ab_v)):
        a[ab] = 0.0
    return np.concatenate(
        [pose.reshape(t_new, -1), g.reshape(t_new, -1), d.reshape(t_new, -1), v.reshape(t_new, -1)], axis=1
    ).astype(np.float32)


def _lire_manifeste(dossier: Path) -> list[dict]:
    fichier = dossier / "manifeste.jsonl"
    if not fichier.exists():
        raise ConfigurationError(f"Manifeste introuvable : {fichier} (lance d'abord l'extraction des points clés).")
    return [json.loads(l) for l in fichier.read_text(encoding="utf-8").splitlines() if l.strip()]


def _ecrire_lignes(chemin: Path, lignes: list[dict]) -> None:
    texte = "".join(json.dumps(l, ensure_ascii=False) + "\n" for l in lignes)
    chemin.write_text(texte, encoding="utf-8")


def generer(
    dossier: Path | str,
    nb_signeurs: int,
    graine: int = 0,
    mots_miroir: set[str] | frozenset[str] = frozenset(),
    signes: set[str] | frozenset[str] | None = None,
) -> int:
    """Génère `nb_signeurs` signeurs fictifs pour chaque clip réel ; renvoie le nombre de clips créés.

    Remplace les clips synthétiques existants. Part uniquement de clips réels ; `signes` limite
    la génération aux mots du vocabulaire (None = tous).
    """
    if nb_signeurs < 0:
        raise ConfigurationError("Le nombre de signeurs synthétiques ne peut pas être négatif.")
    dossier = Path(dossier)
    lignes = _lire_manifeste(dossier)
    for l in lignes:
        if l.get("origine") == ORIGINE:
            (dossier / l["fichier"]).unlink(missing_ok=True)
    reels = sorted(
        (l for l in lignes if l.get("origine") != ORIGINE and (signes is None or l["signe"] in signes)),
        key=lambda l: (l["signe"], l["fichier"]),
    )
    synth, metas = [], []
    for k in range(1, nb_signeurs + 1):
        code = f"{PREFIXE_SIGNEUR}{k:02d}"
        profil = tirer_profil(code, np.random.default_rng(np.random.SeedSequence([graine, k])), gaucher=(k % 2 == 0))
        compteur: dict[str, int] = {}
        for i, src in enumerate(reels):
            miroir = profil.gaucher and src["signe"] in mots_miroir
            p = replace(profil, gaucher=miroir)
            rng = np.random.default_rng(np.random.SeedSequence([graine, k, i]))
            points = transformer(np.load(dossier / src["fichier"])["points"], p, rng)
            compteur[src["signe"]] = compteur.get(src["signe"], 0) + 1
            nom = f"{ORIGINE}__{nom_de_dossier(src['signe'])}__{code}_{compteur[src['signe']]:03d}.npz"
            np.savez_compressed(dossier / nom, points=points)
            ligne = {
                "signe": src["signe"],
                "origine": ORIGINE,
                "signeur": code,
                "fichier": nom,
                "synthetique": True,
                "source": src["fichier"],
                "source_signeur": src["signeur"],
            }
            synth.append(ligne)
            metas.append({**ligne, "profil": {**asdict(p), "decalage": list(p.decalage)}, "miroir": miroir,
                          "graine": graine, "version_synthese": VERSION_SYNTHESE})
    _ecrire_lignes(dossier / "manifeste.jsonl", [l for l in lignes if l.get("origine") != ORIGINE] + synth)
    _ecrire_lignes(dossier / FICHIER_META, metas)
    log.info("%d clips synthétiques (%d signeurs, graine %d)", len(synth), nb_signeurs, graine)
    return len(synth)


def main(argv: list[str] | None = None) -> int:
    """Point d'entrée : génère les signeurs synthétiques à partir des points clés réels."""
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--points", type=Path, default=Path("data/points"))
    p.add_argument("--signeurs", type=int, default=40, help="nombre de signeurs synthétiques par mot (0 = tout supprimer)")
    p.add_argument("--graine", type=int, default=0)
    p.add_argument("--vocabulaire", type=Path, default=Path("config/vocabulaire.json"),
                   help="limite la génération aux mots du vocabulaire (ignoré si le fichier n'existe pas)")
    p.add_argument("--miroir-mots", nargs="*", default=[], help="mots pour lesquels un signeur gaucher est créé (prudence LSF)")
    args = p.parse_args(argv)
    configurer_journal("synthese")
    try:
        signes = set(Vocabulaire.depuis_fichier(args.vocabulaire).signes) if args.vocabulaire.exists() else None
        n = generer(args.points, args.signeurs, args.graine, set(args.miroir_mots), signes)
    except MoteurError as e:
        log.error("%s", e)
        return 1
    print(f"{n} clips synthétiques écrits dans {args.points} (signeurs synth01…synth{args.signeurs:02d}).")
    print("Rappel : à utiliser pour l'entraînement uniquement, jamais pour le test.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
