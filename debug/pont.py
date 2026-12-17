"""Pont de débogage (interface V1 pour développeurs) : lit le flux ZeroMQ de débogage du moteur et le traduit pour le navigateur.

Navigateur -> http://localhost:8090 ; flux d'état en SSE sur /flux. Ne modifie ni le moteur ni le backend.
Reproduit la règle de segmentation du moteur (engine/lsf_engine/segmentation.py) pour montrer pourquoi un geste
commence, continue ou se termine.
"""
import base64
import json
import os
import queue
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import urlopen

import zmq

MOTEUR = os.environ.get("MOTEUR_DEBUG", "tcp://moteur:5556")
BACKEND = os.environ.get("BACKEND", "http://backend:8000")
IMAGES_DEBUT, IMAGES_FIN, LONGUEUR_MIN = 3, 5, 8  # valeurs par défaut du Segmenteur (fix/segmentation-portrait)
VISIBILITE_MIN, MARGE = 0.5, 1.2
verrou = threading.Lock()
cond_jpeg = threading.Condition()


etat = {"derniere_image": None, "meta": None, "jpeg": None, "recu": 0.0, "mono": 0.0}
histo = deque(maxlen=900)      # (t, numero, en_geste, mains_actives)
ring = deque(maxlen=1200)   # points bruts des dernières images (rejeu hors ligne)
reco = []                       # dernières reconnaissances (backend)
abonnes = []   # files d'images (une par navigateur connecté)
verrou_ab = threading.Lock()


def ratio_jpeg(jpeg):
    """largeur / hauteur lues dans l'en-tête JPEG (comme le moteur le fait avec l'image décodée)."""
    import struct
    i = 2
    while i + 9 < len(jpeg):
        if jpeg[i] != 0xFF:
            i += 1
            continue
        if jpeg[i + 1] in (0xC0, 0xC1, 0xC2):
            h, w = struct.unpack(">HH", jpeg[i + 5:i + 9])
            return w / h
        i += 2 + struct.unpack(">H", jpeg[i + 2:i + 4])[0]
    return 1.0


def mains_actives(pts, ratio=1.0):
    """Copie de segmentation.mains_actives avec les détails affichés à l'écran."""
    pose = lambda i: pts[i * 4:i * 4 + 4]
    g, d = pose(11), pose(12)
    if g[3] < VISIBILITE_MIN or d[3] < VISIBILITE_MIN:
        return False, "épaules non visibles", None
    largeur = abs(g[0] - d[0]) * ratio
    if largeur < 1e-6:
        return False, "épaules confondues", None
    limite = (g[1] + d[1]) / 2 + MARGE * largeur
    poignets = {n: (p[3] >= VISIBILITE_MIN and p[1] < limite, round(p[1], 3), round(p[3], 2))
                for n, p in (("gauche", pose(15)), ("droit", pose(16)))}
    return any(v[0] for v in poignets.values()), "ok", {"limite_y": round(limite, 3), "poignets": poignets}


def charge_image(meta, jpeg):
    pts = meta["points"]
    paires = lambda a, n, pas: [[round(pts[a + i * pas], 3), round(pts[a + i * pas + 1], 3)] for i in range(n)]
    return {"numero": meta["numero"], "t": time.time(), "jpeg": base64.b64encode(jpeg).decode(),
            "pose": [[*p, round(pts[i * 4 + 3], 2)] for i, p in enumerate(paires(0, 33, 4))],
            "main_g": paires(132, 21, 3), "main_d": paires(195, 21, 3), "visage": paires(258, 468, 3)}


def boucle_zmq():
    s = zmq.Context.instance().socket(zmq.SUB)
    s.setsockopt(zmq.SUBSCRIBE, b"")
    s.setsockopt(zmq.RCVHWM, 50)
    s.connect(MOTEUR)
    while True:
        parties = s.recv_multipart()
        meta = json.loads(parties[0])
        pts = meta["points"]
        actif, raison, detail = mains_actives(pts, ratio_jpeg(parties[1]))
        with verrou:
            etat.update(derniere_image=meta["numero"], meta=meta, jpeg=parties[1], recu=time.time(),
                        mono=time.monotonic(), actif=actif, raison=raison, detail=detail)
            histo.append((time.time(), meta["numero"], bool(meta["en_geste"]), actif))
            with cond_jpeg:
                cond_jpeg.notify_all()
            ring.append({"numero": meta["numero"], "t": time.time(), "w_h": ratio_jpeg(parties[1]), "points": pts})
        with verrou_ab:
            clients = list(abonnes)
        if clients:
            msg = json.dumps(charge_image(meta, parties[1]))
            for q in clients:
                if q.full():
                    try:
                        q.get_nowait()   # jamais d'attente : on jette l'image la plus ancienne
                    except queue.Empty:
                        pass
                q.put_nowait(msg)


def boucle_backend():
    global reco
    while True:
        try:
            cur = json.load(urlopen(f"{BACKEND}/api/sessions/current", timeout=2))
            data = json.load(urlopen(f"{BACKEND}/api/sessions/{cur['id']}/recognitions", timeout=2))
            decalage = time.time() - time.monotonic()
            from datetime import datetime
            sortie = []
            for x in data[-12:]:
                pub = datetime.fromisoformat(x["timestamp"].replace("Z", "+00:00")).timestamp()
                f = datetime.fromisoformat(x["frame_timestamp"].replace("Z", "+00:00")).timestamp()
                # l'acquisition horodate en horloge monotone, lue ici comme des secondes depuis 1970
                lat = pub - (f + decalage)
                sortie.append({"t": pub, "label": x["top"]["label"], "p": x["top"]["p"], "images": x["end_frame"] - x["start_frame"],
                               "alts": [(a["label"], a["p"]) for a in x["alternatives"][:3]],
                               "lat_s": round(lat, 2) if 0 <= lat < 60 else None, "reconnu": x["recognized"]})
            reco = sortie
        except Exception as exc:  # le débogage ne doit jamais s'arrêter
            reco = [{"erreur": str(exc)}]
        time.sleep(1)


def instantane():
    now = time.time()
    with verrou:
        h = [x for x in histo if now - x[0] <= 30]
        m, jpeg = etat["meta"], etat["jpeg"]
        recent = [x for x in h if now - x[0] <= 2]
        trous = sum(max(0, b[1] - a[1] - 1) for a, b in zip(recent, recent[1:]) if b[1] > a[1])
        fps = (len(recent) / (recent[-1][0] - recent[0][0])) if len(recent) > 1 and recent[-1][0] > recent[0][0] else 0.0
        # images consécutives dans l'état courant (geste actif / repos), comme le Segmenteur
        actives = repos = 0
        for _, _, _, a in reversed(h):
            if a and repos == 0:
                actives += 1
            elif not a and actives == 0:
                repos += 1
            else:
                break
        out = {"t": now, "fps": round(fps, 1), "trous_2s": trous, "age_ms": None if not etat["recu"] else round((now - etat["recu"]) * 1000),
               "numero": etat["derniere_image"], "en_geste": bool(m and m["en_geste"]), "actif": etat.get("actif"),
               "raison": etat.get("raison"), "detail": etat.get("detail"), "actives": actives, "repos": repos,
               "params": {"debut": IMAGES_DEBUT, "fin": IMAGES_FIN, "longueur_min": LONGUEUR_MIN},
               "probas": m and m["probas"], "histo": [[round(x[0] - now, 2), int(x[2]), int(x[3])] for x in h[::3]],
               "reco": reco}
    return out


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path == "/flux":
            q = queue.Queue(maxsize=3)
            with verrou_ab:
                abonnes.append(q)
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            dernier_etat = 0.0
            try:
                while True:
                    try:
                        self.wfile.write(b"event: image\ndata: " + q.get(timeout=0.2).encode() + b"\n\n")
                    except queue.Empty:
                        pass
                    if time.time() - dernier_etat >= 0.2:
                        dernier_etat = time.time()
                        self.wfile.write(b"event: etat\ndata: " + json.dumps(instantane()).encode() + b"\n\n")
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError):
                return
            finally:
                with verrou_ab:
                    if q in abonnes:
                        abonnes.remove(q)
        if self.path == "/portrait.mjpg":
            self.send_response(200)
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=img")
            self.end_headers()
            # Cadence fixe à 15 images/s (l'arrivée des images est irrégulière : rafales de 0 à 120 ms).
            pas, prochain = 1 / 15, time.monotonic()
            try:
                while True:
                    prochain += pas
                    attente = prochain - time.monotonic()
                    if attente > 0:
                        time.sleep(attente)
                    else:
                        prochain = time.monotonic()
                    with verrou:
                        jpg = etat["jpeg"]
                    if jpg is None:
                        continue
                    self.wfile.write(b"--img\r\nContent-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n" % len(jpg) + jpg + b"\r\n")
            except (BrokenPipeError, ConnectionResetError):
                return
        if self.path == "/ring":
            with verrou:
                corps = json.dumps(list(ring)).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(corps)
            return
        corps = open("index.html", "rb").read()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(corps)


if __name__ == "__main__":
    threading.Thread(target=boucle_zmq, daemon=True).start()
    threading.Thread(target=boucle_backend, daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0", 8090), Handler).serve_forever()
