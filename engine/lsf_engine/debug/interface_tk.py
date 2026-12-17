"""Interface Tkinter de débogage du moteur (MOT-06), outil de développement hors conteneur.

    python -m lsf_engine.debug.interface_tk --adresse tcp://127.0.0.1:5556

Affiche l'image reçue avec le squelette (bras, buste, tête, mains), l'état « geste en cours »
et les probabilités du moment, avec pause, pas à pas et retour d'une image. Couche fine :
la logique (lecture, squelette, décodage) est dans les modules testés voisins.
"""
from __future__ import annotations

import argparse
import sys
import tkinter as tk
from tkinter import ttk

import cv2
import zmq

from .lecture import ControleLecture
from .publieur import TrameDebug, decoder
from .squelette import segments_squelette


class Application:
    """Fenêtre Tkinter de débogage : image, squelette, état du geste et probabilités, avec pause et pas à pas."""
    PERIODE_MS = 30

    def __init__(self, racine: tk.Tk, adresse: str) -> None:
        self.racine = racine
        racine.title("Mainsage : débogage du moteur")
        self.lecture = ControleLecture()
        self.socket = zmq.Context.instance().socket(zmq.SUB)
        self.socket.setsockopt(zmq.SUBSCRIBE, b"")
        self.socket.connect(adresse)
        self._photo = None

        self.zone = ttk.Label(racine)
        self.zone.grid(row=0, column=0, columnspan=4, padx=6, pady=6)
        self.etat = ttk.Label(racine, text="En attente du moteur…")
        self.etat.grid(row=1, column=0, columnspan=4, sticky="w", padx=6)
        self.probas = ttk.Label(racine, justify="left", font=("TkFixedFont", 11))
        self.probas.grid(row=2, column=0, columnspan=4, sticky="w", padx=6, pady=4)
        for col, (texte, cmd) in enumerate(
            [("Pause / lecture", self.basculer), ("◀ image", lambda: self.pas(-1)), ("image ▶", lambda: self.pas(1))]
        ):
            ttk.Button(racine, text=texte, command=cmd).grid(row=3, column=col, padx=4, pady=6)
        racine.after(self.PERIODE_MS, self.boucle)

    def basculer(self) -> None:
        """Bascule entre lecture en direct et pause."""
        self.lecture.reprendre() if self.lecture.en_pause else self.lecture.pause()
        self.afficher(self.lecture.courante())

    def pas(self, sens: int) -> None:
        """Avance ou recule d'une image (sens +1 ou -1) en pause."""
        self.afficher(self.lecture.pas(sens))

    def boucle(self) -> None:
        """Reçoit les trames du moteur et rafraîchit l'affichage à intervalle régulier."""
        while self.socket.poll(0):
            self.lecture.ajouter(decoder(self.socket.recv_multipart()))
        if not self.lecture.en_pause:
            self.afficher(self.lecture.courante())
        self.racine.after(self.PERIODE_MS, self.boucle)

    def afficher(self, t: TrameDebug | None) -> None:
        """Dessine une trame : image, squelette, état du geste et probabilités."""
        if t is None:
            return
        image = t.image.copy()
        h, w = image.shape[:2]
        for a, b in segments_squelette(t.points, w, h):
            cv2.line(image, a, b, (0, 255, 0), 2)
        ok, ppm = cv2.imencode(".ppm", image)
        if ok:
            self._photo = tk.PhotoImage(data=ppm.tobytes())
            self.zone.configure(image=self._photo)
        self.etat.configure(
            text=f"image {t.numero}   " + ("GESTE EN COURS" if t.en_geste else "au repos")
            + ("   [pause]" if self.lecture.en_pause else "")
        )
        self.probas.configure(
            text="\n".join(f"{label:<22}{100 * p:5.1f} %" for label, p in (t.probas or [])) or "(aucune reconnaissance)"
        )


def main(argv: list[str] | None = None) -> int:
    """Lance la fenêtre de débogage connectée au moteur (--adresse ZeroMQ)."""
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--adresse", default="tcp://127.0.0.1:5556", help="adresse ZeroMQ du moteur")
    args = p.parse_args(argv)
    racine = tk.Tk()
    Application(racine, args.adresse)
    racine.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
