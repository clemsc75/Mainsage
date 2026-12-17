# Mainsage

Traduction de la langue des signes française (LSF) en français écrit, en direct.
Mini-projet de BTS CIEL 2e année, par l'équipe (interface web, acquisition, moteur, backend).

Le cahier des charges fait foi pour les exigences (ACQ, MOT, BCK, WEB) et le format JSON.

## Contenu

| Dossier | Rôle |
|---|---|
| `docs/` | Cahier des charges et guide d'aide du faux serveur (PDF) ([détails](docs/README.md)) |
| `frontend/` | Interface web (HTML, CSS, JavaScript) ([détails](frontend/README.md)) |
| `fake-server/` | Faux backend FastAPI (REST + WebSocket, traductions rejouées) pour développer l'interface sans moteur ni caméra |
| `backend/` | Vrai backend FastAPI + SQLite, même contrat que le faux serveur, et client terminal de vérification ([détails](backend/README.md)) |
| `acquisition/` | Bloc d'acquisition (jalon 0.2.0) : autofocus logiciel, présélection, PID pan/tilt ONVIF, 5 threads, envoi ZeroMQ ([détails](acquisition/README.md)) |
| `mainsage_logs/` | Logs centralisés (JSON lignes, rotation, masquage des secrets) et lecteur `python -m mainsage_logs` ([détails](mainsage_logs/README.md)) |
| `lancer-tests.sh` | Commande unique qui lance toutes les suites de tests |
| `tools/webrtc-test/` | Banc d'essai de l'horodatage WebRTC dans le navigateur |
| `engine/` | Moteur LSF : enregistrement, extraction MediaPipe, modèle GRU, segmentation, débogage Tkinter |
| `tools/wansview-hotspot/` | Point d'accès Wi-Fi 2,4 GHz temporaire et isolé pour la caméra Wansview |

## Tests

Une seule commande lance toutes les suites (acquisition, faux serveur, point d'accès, front) et affiche un résumé :

```bash
./lancer-tests.sh                 # tout
./lancer-tests.sh acquisition     # un seul bloc : acquisition, faux-serveur, point-acces, front
```

| Bloc | Dossier de tests | Outil |
|---|---|---|
| Acquisition | `acquisition/tests/` | pytest |
| Faux serveur | `fake-server/tests/` | pytest |
| Point d'accès | `tools/wansview-hotspot/tests/` | Bash + pytest |
| Front | `frontend/tests/` | `node --test` (Node 20 ou plus) |

Le backend et le moteur ont leurs propres tests sur leurs branches (`backend/tests/`, `engine/tests/`, voir leur README). La CI lance les mêmes suites à chaque pull request.

## Méthode

TDD (pytest), Conventional Commits (`feat(web): ...`), SemVer (0.y.z jusqu'à la v1), GitFlow : `main`, `develop`, `feature/<sujet>`.
