"""Nettoyage des enregistrements d'un signeur (premiers essais ratés) : clips, métadonnées et points clés.

    python -m lsf_engine.enregistrement.nettoyage --signeur s01 [--mot bonjour] [--points data/points]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path



def _retirer_manifeste(sortie: Path, signeur: str, mot: str | None) -> None:
    manifeste = sortie / "manifeste.jsonl"
    if not manifeste.exists():
        return
    gardees = []
    for ligne in manifeste.read_text(encoding="utf-8").splitlines():
        if not ligne.strip():
            continue
        m = json.loads(ligne)
        if m.get("origine") == "maison" and m["signeur"] == signeur and (mot is None or m["signe"] == mot):
            (sortie / m["fichier"]).unlink(missing_ok=True)
        else:
            gardees.append(ligne)
    manifeste.write_text("".join(l + "\n" for l in gardees), encoding="utf-8")


def supprimer_points(sortie: Path | str, signe: str, signeur: str, chemin_clip: Path) -> None:
    """Retire les points clés d'un seul clip enregistré (fichier .npz et ligne du manifeste)."""
    from ..extraction_lot import Clip, _nom_npz

    sortie = Path(sortie)
    nom = _nom_npz(Clip(signe, chemin_clip, "maison", signeur))
    (sortie / nom).unlink(missing_ok=True)
    manifeste = sortie / "manifeste.jsonl"
    if manifeste.exists():
        gardees = [l for l in manifeste.read_text(encoding="utf-8").splitlines()
                   if l.strip() and json.loads(l)["fichier"] != nom]
        manifeste.write_text("".join(l + "\n" for l in gardees), encoding="utf-8")


def purger(racine: Path | str, signeur: str, mot: str | None = None, points: Path | str | None = None) -> int:
    """Efface les exemples du signeur (d'un seul mot si `mot`) ; renvoie le nombre de clips supprimés."""
    racine = Path(racine)
    fichier = racine / "meta.jsonl"
    if not fichier.exists():
        return 0
    lignes = [json.loads(l) for l in fichier.read_text(encoding="utf-8").splitlines() if l.strip()]
    gardees, supprimes = [], 0
    for m in lignes:
        if m["signeur"] == signeur and (mot is None or m["signe"] == mot):
            (racine / m["fichier"]).unlink(missing_ok=True)
            supprimes += 1
        else:
            gardees.append(m)
    fichier.write_text("".join(json.dumps(m, ensure_ascii=False) + "\n" for m in gardees), encoding="utf-8")
    if points:
        _retirer_manifeste(Path(points), signeur, mot)
    return supprimes


def main(argv: list[str] | None = None) -> int:
    """Supprime les enregistrements (et leurs points clés) d'un signeur ou d'un mot, avec confirmation."""
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--signeur", required=True)
    p.add_argument("--mot", help="un seul mot (sinon tous les mots du signeur)")
    p.add_argument("--racine", default="data/enregistrements", type=Path)
    p.add_argument("--points", type=Path, help="dossier des points clés à nettoyer aussi")
    p.add_argument("--oui", action="store_true", help="ne pas demander de confirmation")
    args = p.parse_args(argv)
    cible = f"« {args.mot} » de {args.signeur}" if args.mot else f"tous les mots de {args.signeur}"
    if not args.oui and input(f"Supprimer définitivement {cible} (clips, métadonnées, points) ? [o/N] ").strip().lower() != "o":
        print("Annulé.")
        return 1
    print(f"{purger(args.racine, args.signeur, args.mot, args.points)} clip(s) supprimé(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
