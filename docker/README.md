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

## Tests du compose

```bash
python -m pytest docker -q
```
