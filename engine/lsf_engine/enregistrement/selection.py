"""Choix interactif du signeur et du signe (la saisie et l'affichage sont injectés pour les tests)."""
from __future__ import annotations

from pathlib import Path
from typing import Callable

from .reference import rechercher_signes


def choisir_signeur(existants: dict[str, int], nouveau: str, saisie: Callable[[str], str],
                    sortie: Callable[[str], None]) -> str:
    """Un signeur déjà présent par son numéro, ou `n` pour le code `nouveau`. Personne encore : `nouveau`."""
    if not existants:
        return nouveau
    codes = list(existants)
    while True:
        sortie("\nQui enregistre ?")
        for i, code in enumerate(codes, 1):
            sortie(f"  {i}) {code}  ({existants[code]} exemples)")
        sortie(f"  n) nouveau signeur ({nouveau})")
        reponse = saisie("Choix : ").strip().lower()
        if reponse == "n":
            return nouveau
        if reponse.isdigit() and 1 <= int(reponse) <= len(codes):
            return codes[int(reponse) - 1]
        sortie("Choix invalide.")


def choisir_signe(texte: str, base: Path | None, saisie: Callable[[str], str],
                  sortie: Callable[[str], None]) -> str:
    """Propose les signes de la base parlr proches du texte tapé ; Entrée garde le texte tel quel."""
    propositions = rechercher_signes(base, texte) if base else []
    if not propositions:
        return texte
    sortie(f"Signes de la base parlr proches de « {texte} » (la vidéo de référence sera affichée) :")
    for i, p in enumerate(propositions, 1):
        sortie(f"  {i:2d}) {p}")
    reponse = saisie("Numéro à utiliser, ou Entrée pour garder « %s » tel quel : " % texte).strip()
    if reponse.isdigit() and 1 <= int(reponse) <= len(propositions):
        return propositions[int(reponse) - 1]
    return texte
