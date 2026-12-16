"""Extraction des points clés par lot : jeu public parlr/lsf-data et enregistrements maison.

Sortie : un .npz par vidéo (`points`, forme (images, 1662)) et un `manifeste.jsonl`.
L'extraction reprend là où elle s'est arrêtée (clips déjà présents ignorés).

    python -m lsf_engine.extraction_lot --parlr ../../mainsage-data/lsf-demo \
        --enregistrements data/enregistrements --sortie data/points
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .enregistrement.session import nom_de_dossier
from .errors import MoteurError
from .keypoints import Extracteur, extraire_video
from .vocabulaire import Vocabulaire
from .journal import configurer_journal

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Clip:
    """Vidéo à traiter : signe, chemin, origine (jeu public ou enregistrement maison) et signeur."""
    signe: str
    chemin: Path
    origine: str  # "parlr" (jeu public, démonstration) ou "maison" (enregistrements)
    signeur: str


def lister_parlr(racine: Path | str, vocabulaire: Vocabulaire) -> list[Clip]:
    """Liste les clips du jeu public PARLR qui font partie du vocabulaire."""
    racine = Path(racine)
    entrees = json.loads((racine / "vocabulaire.json").read_text(encoding="utf-8"))
    clips = []
    for e in entrees:
        chemin = racine / "videos" / e["video"]
        if e["key"] in vocabulaire.signes and chemin.exists():
            clips.append(Clip(e["key"], chemin, "parlr", "parlr"))
    return clips


def lister_enregistrements(racine: Path | str) -> list[Clip]:
    racine = Path(racine)
    fichier = racine / "meta.jsonl"
    if not fichier.exists():
        return []
    clips = []
    for ligne in fichier.read_text(encoding="utf-8").splitlines():
        m = json.loads(ligne)
        chemin = racine / m["fichier"]
        if chemin.exists():
            clips.append(Clip(m["signe"], chemin, "maison", m["signeur"]))
    return clips


def _nom_npz(clip: Clip) -> str:
    return f"{clip.origine}__{nom_de_dossier(clip.signe)}__{clip.chemin.stem}.npz"


def extraire_lot(clips: list[Clip], sortie: Path | str, extracteur: Extracteur) -> int:
    """Extrait les clips non encore traités ; renvoie le nombre de clips ajoutés."""
    sortie = Path(sortie)
    sortie.mkdir(parents=True, exist_ok=True)
    manifeste = sortie / "manifeste.jsonl"
    deja = set()
    if manifeste.exists():
        deja = {json.loads(l)["fichier"] for l in manifeste.read_text(encoding="utf-8").splitlines()}
    ajoutes = 0
    a_traiter = [c for c in clips if _nom_npz(c) not in deja]  # la progression ne compte que ce qui reste à faire
    with manifeste.open("a", encoding="utf-8") as f:
        for clip in a_traiter:
            nom = _nom_npz(clip)
            try:
                points = extraire_video(clip.chemin, extracteur)
            except MoteurError as e:
                log.warning("Clip ignoré (%s) : %s", clip.chemin, e)
                continue
            np.savez_compressed(sortie / nom, points=points)
            f.write(
                json.dumps(
                    {"signe": clip.signe, "origine": clip.origine, "signeur": clip.signeur, "fichier": nom},
                    ensure_ascii=False,
                )
                + "\n"
            )
            f.flush()
            ajoutes += 1
            log.info("%d/%d %s", ajoutes, len(a_traiter), clip.signe)
    return ajoutes


def main(argv: list[str] | None = None) -> int:
    """Point d'entrée : extrait les points clés MediaPipe des vidéos (jeu public et enregistrements) vers un dossier de points clés."""
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--parlr", type=Path, help="dossier du dépôt parlr/lsf-data cloné")
    p.add_argument("--enregistrements", type=Path, help="dossier de l'outil d'enregistrement")
    p.add_argument("--sortie", type=Path, default=Path("data/points"))
    p.add_argument("--vocabulaire", type=Path, default=Path("config/vocabulaire.json"))
    p.add_argument("--complexite", type=int, default=1, choices=(0, 1, 2), help="MediaPipe : 0 = lite")
    args = p.parse_args(argv)
    configurer_journal("extraction")
    try:
        vocab = Vocabulaire.depuis_fichier(args.vocabulaire)
        clips: list[Clip] = []
        if args.parlr:
            clips += lister_parlr(args.parlr, vocab)
        if args.enregistrements:
            clips += [c for c in lister_enregistrements(args.enregistrements) if c.signe in vocab.signes]
        if not clips:
            log.error("Aucun clip trouvé : vérifie --parlr, --enregistrements et le vocabulaire.")
            return 1
        from .keypoints import ExtracteurMediaPipe

        extracteur = ExtracteurMediaPipe(args.complexite)
        try:
            n = extraire_lot(clips, args.sortie, extracteur)
        finally:
            extracteur.fermer()
        log.info("%d clips extraits dans %s", n, args.sortie)
    except MoteurError as e:
        log.error("%s", e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
