"""Lecteur de logs : `python -m mainsage_logs [-n 50] [-f] [--source acquisition] [--niveau ERROR]`."""
from __future__ import annotations

import argparse
import sys
import time

from .journal import dossier_logs
from .lecture import formater, lire_dernieres, suivre_lignes


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="mainsage_logs", description="Affiche les derniers logs de toutes les sources.")
    p.add_argument("-n", type=int, default=50, help="nombre de lignes (défaut 50)")
    p.add_argument("-f", "--suivre", action="store_true", help="continue d'afficher les nouvelles lignes")
    p.add_argument("--source", help="une seule source (nom du fichier sans .jsonl)")
    p.add_argument("--niveau", help="niveau minimal (INFO, WARNING, ERROR...)")
    p.add_argument("--dossier", help="dossier des logs (défaut : MAINSAGE_LOG_DIR)")
    a = p.parse_args(argv)
    dossier = dossier_logs({"MAINSAGE_LOG_DIR": a.dossier} if a.dossier else None)
    if not dossier.is_dir():
        print(f"Aucun dossier de logs : {dossier}", file=sys.stderr)
        return 1
    suivi = suivre_lignes(dossier, a.source, a.niveau) if a.suivre else None
    for e in lire_dernieres(dossier, a.n, a.source, a.niveau):
        print(formater(e))
    try:
        while suivi:
            for e in suivi.nouvelles():
                print(formater(e), flush=True)
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
