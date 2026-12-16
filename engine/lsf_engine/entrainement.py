"""Entraînement et évaluation (top 1 / top 3) du modèle GRU.

    python -m lsf_engine.entrainement --points data/points --signeurs-test s02 \
        --sortie models/lsf-0.3.0.pt

Utilise CUDA si disponible (PC fixe RTX 4070), sinon le processeur.
"""
from __future__ import annotations

import argparse
import json
import logging
import random
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import torch
from torch import nn

from .augmentation import augmenter
from .dataset import Exemple, charger_exemples, choisir_clips_test, separer
from .errors import ConfigurationError, MoteurError
from .modele import ModeleGRU, sauvegarder_modele
from .pretraitement import DIM_REDUITE
from .vocabulaire import Vocabulaire
from .journal import configurer_journal

log = logging.getLogger(__name__)
VERSION_MODELE = "0.3.0"


@dataclass(frozen=True)
class Reglages:
    """Hyperparamètres de l'entraînement (époques, taille de lot, taux d'apprentissage, taille cachée, longueur, graine)."""
    epoques: int = 80
    taille_lot: int = 32
    multiplicateur_augmentation: int = 30  # copies augmentées de chaque exemple par époque
    lr: float = 2e-3
    hidden: int = 128
    longueur: int = 32
    graine: int = 0


def precision_topk(logits: torch.Tensor, cibles: torch.Tensor, k: int) -> float:
    """Part des exemples dont la bonne classe est dans les k meilleures prédictions."""
    k = min(k, logits.shape[1])
    top = logits.topk(k, dim=1).indices
    return (top == cibles[:, None]).any(dim=1).float().mean().item()


def _device() -> torch.device:
    return torch.device("cuda" if torch.cuda.is_available() else "cpu")


def entrainer(train: list[Exemple], vocabulaire: Vocabulaire, r: Reglages) -> ModeleGRU:
    """Entraîne le modèle GRU sur les exemples (avec augmentation) et le renvoie."""
    if not train:
        raise ConfigurationError("Aucun exemple d'entraînement.")
    random.seed(r.graine), np.random.seed(r.graine), torch.manual_seed(r.graine)
    rng = np.random.default_rng(r.graine)
    dev = _device()
    log.info("Entraînement sur %s, %d exemples", dev, len(train))
    modele = ModeleGRU(DIM_REDUITE, len(vocabulaire), hidden=r.hidden).to(dev)
    opt = torch.optim.AdamW(modele.parameters(), lr=r.lr, weight_decay=1e-2)
    perte = nn.CrossEntropyLoss(label_smoothing=0.05)
    classes = np.array([e.classe for e in train])
    for epoque in range(r.epoques):
        modele.train()
        ordre = rng.permutation(len(train) * r.multiplicateur_augmentation) % len(train)
        total = 0.0
        for debut in range(0, len(ordre), r.taille_lot):
            idx = ordre[debut : debut + r.taille_lot]
            x = np.stack([augmenter(train[i].x, rng) for i in idx])
            xb = torch.from_numpy(x).to(dev)
            yb = torch.from_numpy(classes[idx]).long().to(dev)
            opt.zero_grad()
            l = perte(modele(xb), yb)
            l.backward()
            nn.utils.clip_grad_norm_(modele.parameters(), 1.0)
            opt.step()
            total += l.item() * len(idx)
        if epoque % 10 == 0 or epoque == r.epoques - 1:
            log.info("époque %d/%d perte %.4f", epoque + 1, r.epoques, total / len(ordre))
    return modele.cpu()


@torch.no_grad()
def evaluer(modele: ModeleGRU, test: list[Exemple]) -> dict[str, float]:
    """Mesure les précisions top 1 et top 3 sur de vrais clips ; refuse un jeu de test vide ou synthétique."""
    if not test:
        raise ConfigurationError("Aucun exemple de test : enregistre des signeurs à part (--signeurs-test) ou utilise --test-par-mot.")
    if any(e.synthetique for e in test):
        raise ConfigurationError("Le jeu de test contient des clips synthétiques : l'évaluation exige de vrais enregistrements.")
    modele.eval()
    x = torch.from_numpy(np.stack([e.x for e in test]))
    y = torch.tensor([e.classe for e in test])
    logits = modele(x)
    return {"top1": precision_topk(logits, y, 1), "top3": precision_topk(logits, y, 3), "n": len(test)}


def validation_croisee(exemples: list[Exemple], vocabulaire: Vocabulaire, r: Reglages) -> dict:
    """Un signeur réel mis de côté à tour de rôle : entraînement sur les autres (réels + synthétiques
    qui n'en dérivent pas), test sur ses seuls vrais clips.

    Le score honnête est celui d'un signeur inconnu ; avec peu de signeurs il reste très incertain.
    """
    reels = sorted({e.signeur for e in exemples if not e.synthetique})
    if len(reels) < 2:
        raise ConfigurationError("La validation croisée demande au moins deux vrais signeurs.")
    folds = []
    for signeur in reels:
        train, test = separer(exemples, {signeur})
        log.info("Pli « %s mis de côté » : %d exemples d'entraînement, %d vrais clips de test", signeur, len(train), len(test))
        mesures = evaluer(entrainer(train, vocabulaire, r), test)
        n_synth = sum(e.synthetique for e in train)
        folds.append({"signeur": signeur, **mesures, "train_reel": len(train) - n_synth, "train_synthetique": n_synth})
    n = sum(f["n"] for f in folds)
    return {
        "folds": folds,
        "n": n,
        "top1_global": sum(f["top1"] * f["n"] for f in folds) / n,
        "top3_global": sum(f["top3"] * f["n"] for f in folds) / n,
        "top1_moyen": sum(f["top1"] for f in folds) / len(folds),
        "top3_moyen": sum(f["top3"] for f in folds) / len(folds),
        "test_reel_uniquement": True,
    }


def main(argv: list[str] | None = None) -> int:
    """Point d'entrée de l'entraînement : séparation test, validation croisée, sauvegarde du modèle et des mesures."""
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--points", type=Path, default=Path("data/points"))
    p.add_argument("--vocabulaire", type=Path, default=Path("config/vocabulaire.json"))
    p.add_argument("--signeurs-test", nargs="*", default=[], help="codes des signeurs réservés au test")
    p.add_argument("--test-par-mot", type=int, default=0, help="réserve les K derniers vrais clips de chaque signe au test")
    p.add_argument("--validation-croisee", action="store_true",
                   help="teste chaque vrai signeur à tour de rôle (entraîné sur les autres), puis entraîne le modèle final sur tout")
    p.add_argument("--sans-synthetique", action="store_true", help="ignore les signeurs synthétiques")
    p.add_argument("--sortie", type=Path, default=Path("models/lsf-0.3.0.pt"))
    p.add_argument("--epoques", type=int, default=Reglages.epoques)
    p.add_argument("--multiplicateur", type=int, default=Reglages.multiplicateur_augmentation,
                   help="copies augmentées de chaque exemple par époque (à baisser quand il y a beaucoup de synthétique)")
    args = p.parse_args(argv)
    configurer_journal("entrainement")
    try:
        r = Reglages(epoques=args.epoques, multiplicateur_augmentation=args.multiplicateur)
        vocab = Vocabulaire.depuis_fichier(args.vocabulaire)
        exemples = charger_exemples(args.points, vocab, r.longueur)
        if args.sans_synthetique:
            exemples = [e for e in exemples if not e.synthetique]
        if args.validation_croisee:
            res = validation_croisee(exemples, vocab, r)
            for f in res["folds"]:
                log.info("Signeur %s mis de côté : top1 %.1f %%, top3 %.1f %% (%d vrais clips)", f["signeur"], 100 * f["top1"], 100 * f["top3"], f["n"])
            log.info("Global : top1 %.1f %%, top3 %.1f %% (%d vrais clips)", 100 * res["top1_global"], 100 * res["top3_global"], res["n"])
            args.sortie.parent.mkdir(parents=True, exist_ok=True)
            args.sortie.with_suffix(".validation-croisee.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
            modele = entrainer(exemples, vocab, r)  # modèle final : tous les signeurs, réels et synthétiques
            sauvegarder_modele(modele, vocab, r.longueur, args.sortie, VERSION_MODELE)
            log.info("Modèle final enregistré : %s", args.sortie)
            return 0
        clips_test = choisir_clips_test(exemples, args.test_par_mot) if args.test_par_mot else frozenset()
        train, test = separer(exemples, set(args.signeurs_test), clips_test)
        n_synth = sum(e.synthetique for e in train)
        log.info("Entraînement : %d clips réels + %d clips synthétiques ; test : %d vrais clips.", len(train) - n_synth, n_synth, len(test))
        modele = entrainer(train, vocab, r)
        sauvegarder_modele(modele, vocab, r.longueur, args.sortie, VERSION_MODELE)
        log.info("Modèle enregistré : %s", args.sortie)
        if test:
            mesures = evaluer(modele, test)
            log.info("Test : top1 %.1f %%, top3 %.1f %% (%d exemples)", 100 * mesures["top1"], 100 * mesures["top3"], mesures["n"])
            mesures |= {"train_reel": len(train) - n_synth, "train_synthetique": n_synth, "test_reel_uniquement": True}
            args.sortie.with_suffix(".mesures.json").write_text(json.dumps(mesures), encoding="utf-8")
        else:
            log.warning("Pas de jeu de test : précision non mesurée.")
    except MoteurError as e:
        log.error("%s", e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
