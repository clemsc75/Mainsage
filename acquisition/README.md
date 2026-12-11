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
| `detector.py`, `framing.py` | Détection de personne (HOG OpenCV, remplaçable) et recadrage 9:16 | ACQ-03 |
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

OpenCV est limité à la série 4 : la 5 ne fournit plus le détecteur HOG.

## Lancement

Copier `.env.example` en `.env`, l'adapter, puis (depuis la racine du dépôt) :

```bash
set -a; . acquisition/.env; set +a
acquisition/.venv/bin/python -m acquisition
```

Avec un fichier vidéo comme `ACQ_SOURCE`, la correction pan/tilt est désactivée.
Pour le pan/tilt réel, renseigner `ACQ_ONVIF_*` (identifiants dans `.env` seulement).

## Non vérifié sur le matériel

- Le contrôleur ONVIF (`ContinuousMove`, `Stop`) est testé avec un faux transport SOAP, jamais
  sur la vraie caméra : le support PTZ de la Wansview Q5 reste à confirmer.
- Les gains PID par défaut sont validés sur une boucle fermée simulée, pas sur la caméra.
- Le détecteur HOG est un choix de départ léger ; à comparer à un autre détecteur sur vidéo réelle.
- La charge CPU du ThinkPad n'est pas mesurée.
