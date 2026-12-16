# Mainsage

Traduction de la langue des signes française (LSF) en français écrit, en direct.
Mini-projet de BTS CIEL 2e année, par Iuliana Pelipetcaia (interface web) et Clément Simonin (acquisition, moteur, backend).

Le cahier des charges fait foi pour les exigences (ACQ, MOT, BCK, WEB) et le format JSON.

## Contenu

| Dossier | Rôle |
|---|---|
| `docs/` | Cahier des charges et guide d'aide du faux serveur (PDF) |
| `fake-server/` | Faux backend FastAPI (REST + WebSocket, traductions rejouées) pour développer l'interface sans moteur ni caméra |
| `backend/` | Vrai backend FastAPI + SQLite, même contrat que le faux serveur, et client terminal de vérification ([détails](backend/README.md)) |
| `acquisition/` | Bloc d'acquisition (jalon 0.2.0) : autofocus logiciel, présélection, PID pan/tilt ONVIF, 5 threads, envoi ZeroMQ ([détails](acquisition/README.md)) |
| `mainsage_logs/` | Logs centralisés (JSON lignes, rotation, masquage des secrets) et lecteur `python -m mainsage_logs` ([détails](mainsage_logs/README.md)) |
| `tools/webrtc-test/` | Banc d'essai de l'horodatage WebRTC dans le navigateur |
| `engine/` | Moteur LSF : enregistrement, extraction MediaPipe, modèle GRU, segmentation, débogage Tkinter |
| `tools/wansview-hotspot/` | Point d'accès Wi-Fi 2,4 GHz temporaire et isolé pour la caméra Wansview |

## Méthode

TDD (pytest), Conventional Commits (`feat(web): ...`), SemVer (0.y.z jusqu'à la v1), GitFlow : `main`, `develop`, `feature/<sujet>`.
