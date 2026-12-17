# Backend Mainsage

FastAPI + SQLite (SQLAlchemy 2, Alembic). Même contrat (REST + WebSocket) que le [faux serveur](../fake-server/README.md) : le front change seulement d'adresse, pas de code. Exigences : BCK-01 à BCK-04 (BCK-05, le mode phrase avec modèle de langue, est prévu après la v1).

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env               # valeurs par défaut utilisables telles quelles
uvicorn app.main:app --env-file .env   # http://localhost:8000
pytest --cov=app --cov=client_terminal
```

Documentation OpenAPI : `/docs`, `/redoc`, `/openapi.json`. La base est créée et migrée au démarrage (`data/mainsage.db`, ignorée par Git). Nouvelle migration : `alembic revision --autogenerate -m "..."` (avec `-x`/`sqlalchemy.url` ou `MAINSAGE_DB_URL`).

## Tests

Dossier `backend/tests/`, commande unique : `pytest` (ajouter `--cov=app --cov=client_terminal` pour la couverture).

| Fichier | Ce qu'il vérifie |
|---|---|
| `test_api.py` | Routes REST et WebSocket |
| `test_contract.py` | Modèles identiques à ceux du faux serveur |
| `test_camera.py` | Détection de la caméra via MediaMTX |
| `test_journal.py` | Journaux structurés |
| `test_migrations.py` | Migrations Alembic |
| `test_client_terminal.py` | Client terminal |

## Contrat

Identique au faux serveur (vérifié par `tests/test_contract.py`) : `GET /api/status`, `GET|PUT /api/settings`, `GET|PUT /api/source`, `POST /api/source/file`, `GET /api/sessions`, `GET /api/sessions/current`, `GET /api/sessions/{id}/recognitions`, `POST /api/recognitions`, WebSocket `/ws` (`status`, `translation`, `gesture_state`, plus `correction` et `sentence_final` pour le mode phrase à venir).

Ajouts, sans effet sur le front :

| Route | Qui | Rôle |
|---|---|---|
| `GET /api/source` | acquisition | savoir quelle source lire |
| `POST /api/engine/heartbeat` | moteur | signe de vie, `{"fps_after_selection": 8.4}` optionnel ; sans signe ni traduction depuis 30 s, `engine_active` passe à `false` |
| `POST /api/engine/gesture` | moteur | `{"state": "signing"\|"waiting", "frame_timestamp": ...}`, relayé en `gesture_state` |

## Ce que fait le backend

- **Message moteur** (`POST /api/recognitions`, format du cahier §5) : validé par Pydantic, horodaté à la réception (`received_at`), rattaché à la session (créée à la première traduction ; une nouvelle session clôt la précédente), stocké avec ses alternatives dans leur ordre, puis diffusé en WebSocket.
- **Horodatage de l'image d'origine** : `frame_timestamp` si le moteur l'envoie (image où le signe se termine), sinon repli sur `timestamp`. Le front l'affiche quand la vidéo atteint cet instant (WEB-02). **Le moteur doit donc envoyer `frame_timestamp`** (horodatage de l'image `end_frame` reçu de l'acquisition) pour que la synchronisation soit exacte.
- **Seuil de confiance** (réglage, effet immédiat) : sous le seuil, le mot devient « signe non reconnu » et reste visible dans les alternatives, comme dans le moteur (MOT-04).
- **Latence** (`/api/status`) : délai mesuré entre `frame_timestamp` et la réception de la dernière traduction.
- **Caméra connectée** : interroge l'API de MediaMTX (`/v3/paths/get/<chemin>`, `ready`). À activer côté MediaMTX : `api: yes`, `apiAddress: 127.0.0.1:9997`.
- **Source fichier** : extensions `.mp4 .avi .mov .mkv .webm .m4v`, taille limitée (`MAINSAGE_MAX_UPLOAD_MB`), enregistré sous un nom aléatoire dans `MAINSAGE_UPLOAD_DIR`. C'est un choix explicite de l'utilisateur ; aucune vidéo n'est enregistrée autrement (RGPD : seuls les mots et horodatages vont en base).
- Réglages conservés en base entre deux démarrages.

## Client terminal

Vérifie le backend sans le front : affiche ce qui est signé (mot, probabilité, alternatives, latence, état du geste) et ouvre la caméra WebRTC (page MediaMTX, `video_url` de `/api/status`) dans le navigateur. Reconnexion automatique.

```bash
python -m client_terminal                       # backend sur http://localhost:8000
python -m client_terminal --url http://192.168.1.20:8000 --no-browser --no-color
```

Essai sans moteur : `curl -XPOST localhost:8000/api/recognitions -H 'content-type: application/json' -d @message.json` avec l'exemple du cahier §5.
