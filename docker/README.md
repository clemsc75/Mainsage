# Déploiement Docker Compose

Un conteneur par bloc : `mediamtx`, `acquisition`, `moteur` (MediaPipe + GRU PyTorch, CPU), `backend` (FastAPI, SQLite dans le volume `donnees-backend`), `frontend` (nginx, fichiers statiques de `frontend/`).

## Lancer

```bash
cp .env.example .env        # puis renseigner CAMERA_RTSP_URL (jamais commité)
mkdir -p models             # y déposer le modèle entraîné, par ex. models/lsf-0.3.0.pt
docker compose up --build
```

- Interface : http://localhost:8080 — API : http://localhost:8000/docs — vidéo WebRTC : http://localhost:8889/cam
- Le flux d'images (ZeroMQ, port 5555) et l'API MediaMTX (9997) restent dans le réseau Docker.
- Le modèle n'est pas dans l'image : il est monté en lecture seule depuis `MODELES_DIR`. Sans lui, le moteur s'arrête avec un message d'erreur et redémarre en boucle.
- Pour un navigateur sur une autre machine, renseigner `WEBRTC_HOTE` (adresse de l'hôte) et `CORS_ORIGINES`. Le script du front vise `localhost:8000` : à adapter côté front si besoin.
- La caméra n'accepte qu'une connexion RTSP : seule MediaMTX s'y connecte.

## Journal centralisé

Le conteneur `logs` reçoit les lignes JSON de `acquisition`, `moteur` et `backend` (variable `MAINSAGE_LOG_URL`) et les range par source dans `MAINSAGE_LOG_DIR` (par défaut `../mainsage-logs`, à côté du dépôt). Lecture : `python -m mainsage_logs -n 100` (voir `mainsage_logs/README.md`). Les scripts lancés hors Docker (enregistreur, acquisition locale) envoient au même collecteur avec `MAINSAGE_LOG_URL=http://localhost:9880/logs` ; si le conteneur est absent, ils écrivent dans le même dossier. Le port 9880 n'est publié que sur `127.0.0.1`.

## Tests du compose

```bash
python -m pytest docker -q
```

## Caméra derrière le point d'accès Wansview (Linux)

Le pare-feu de `tools/wansview-hotspot` bloque tout trafic transféré vers le Wi-Fi (règle `oifname "$wifi" drop` du garde) : un conteneur en réseau « bridge » ne joint pas la caméra. La surcharge `compose.hote.yaml` place seulement `mediamtx` en réseau hôte ; `acquisition` et `backend` le joignent par `host-gateway`.

```bash
docker compose -f compose.yaml -f compose.hote.yaml up --build
```

L'adresse de la caméra change à chaque renouvellement DHCP : ne la figez pas dans `.env`. Résolvez-la par l'adresse matérielle et passez l'URL pour cette seule commande (une variable du shell prime sur `.env`, rien n'est réécrit) :

```bash
set -a && . ./.env && set +a && IP=$(ip -4 neigh show dev wlp2s0 | awk '/lladdr f0:c8:14:87:33:65/ && !/FAILED/ {print $1; exit}') && CAMERA_RTSP_URL=$(printf '%s' "$CAMERA_RTSP_URL" | sed -E "s#@[0-9.]+:#@$IP:#") docker compose -f compose.yaml -f compose.hote.yaml up -d
```

MediaMTX écoute alors sur les interfaces du PC (RTSP 8554 sans authentification) : à réserver à un réseau de confiance. Sous Docker Desktop (Windows) la surcharge est inutile : le réseau bridge sort par l'hôte et joint la caméra sur son réseau local.
