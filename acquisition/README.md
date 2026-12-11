# Acquisition (jalon 0.2.0)

Bloc d'acquisition, traitement et calibrage du cahier des charges (ACQ-01 à ACQ-07).
Il lit une source (flux RTSP de MediaMTX ou fichier vidéo), garde le signeur cadré,
ne transmet au moteur que les images utiles et corrige l'orientation de la caméra.

```
capture --> autofocus --> sélection --> envoi (JPEG, ZeroMQ PUSH)
               \--> correction PTZ (PID, zone morte, ONVIF)
```

Chaque flèche est une file bornée qui abandonne la plus ancienne image : le retard
ne s'accumule pas et la capture n'attend jamais.

| Module | Rôle | Exigence |
|---|---|---|
| `sources.py` | Fichier ou RTSP avec reconnexion automatique | ACQ-01 |
| `sharpness.py` | Netteté (variance du laplacien) | ACQ-02 |
| `detector.py`, `framing.py`, `smoothing.py` | Détection du signeur (posture MediaPipe, HOG en secours), maintien et lissage de la boîte, recadrage 9:16 | ACQ-03 |
| `pid.py`, `tracking.py`, `ptz.py`, `onvif_ptz.py` | PID, suivi pan/tilt, contrôleur ONVIF | ACQ-04 |
| `selection.py` | Présélection par seuil de différence (%) | ACQ-05 |
| `pipeline.py` | Les 5 threads | ACQ-07 |
| `sender.py` | JPEG + en-tête JSON (numéro, horodatage), ZeroMQ PUSH | ACQ-07 |

ACQ-06 (flux complet vers le navigateur) est assuré par MediaMTX, sans code ici.

## Installation et tests

```bash
cd acquisition
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt -r requirements-dev.txt
.venv/bin/python -m pytest -q
```

OpenCV (contrib) est limité à la série 4, comme MediaPipe 0.10.21 (dernière version qui embarque ses modèles de posture dans le paquet, sans téléchargement).

## Lancement

Copier `.env.example` en `.env`, l'adapter, puis (depuis la racine du dépôt) :

```bash
set -a; . acquisition/.env; set +a
acquisition/.venv/bin/python -m acquisition
```

Avec un fichier vidéo comme `ACQ_SOURCE`, la correction pan/tilt est désactivée.
Pour le pan/tilt réel, renseigner `ACQ_ONVIF_*` (identifiants dans `.env` seulement).

## Mesures sur la Wansview Q5 (2026-12-11)

- L'image lue par OpenCV est en retard d'environ **1,3 s** sur ce que fait la caméra.
- Chaque ordre ONVIF met environ **0,5 s** à arriver (une impulsion de 0,3 s dure en pratique ~0,8 s).
- La caméra tourne à **vitesse fixe** dès qu'un ordre est non nul (~0,3 demi-largeur d'image par impulsion de 0,3 s), quelle qu'en soit la valeur.
- Elle ne gère ni `GotoHomePosition` ni `AbsoluteMove` (« Service Not Supported ») ; son service PTZ n'est annoncé que pour la catégorie « All ».
- Un PID continu oscille avec ce retard : le suivi travaille donc **par impulsions** (0,3 s) suivies d'une pause de 1,3 s (flux lu par ffmpeg), avec une zone morte de 20 %.
  Le recentrage prend 2 à 3 impulsions (5 à 8 s), puis la caméra reste immobile.
- Le tilt est coupé par défaut (`ACQ_TILT_ENABLED=1` pour l'activer) : seul le pan suit le signeur.
- Pistes pour un suivi plus réactif : un flux moins retardé (lecture RTSP sans OpenCV), des appels ONVIF plus rapides (connexion persistante).

## Pistes d'amélioration (après la v1)

- **Rester sur la même personne** : `ACQ_LOCK_TARGET=1` limite l'analyse à la zone autour de la dernière position (repli sur l'image entière si la cible reste dans la zone). Désactivé par défaut : sur un seul signeur il coûte quelques % de détections (94 % contre 97 à 100 % mesuré) ; à essayer avec deux personnes.
- Suivi plus fluide : ordres ONVIF plus rapides (connexion persistante), puis impulsions proportionnelles à l'écart.
- Recherche après sortie du champ : elle ne vise que le bord touché (haut, gauche, droite) pendant 3 impulsions.
- Garde-fou du tilt en butée (ne plus réessayer quand l'écart ne diminue pas).

## Non vérifié sur le matériel

- Le tilt automatique n'a pas été essayé avec les réglages actuels.
- Charge mesurée le 2026-12-11 sur le ThinkPad (16 threads) avec le flux 1080p : ~1,1 cœur (≈7 %) et ~400 Mo de mémoire.
- Le détecteur de posture est validé sur un seul signeur, dans une pièce.
