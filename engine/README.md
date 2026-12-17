# Moteur LSF (jalon 0.3.0)

Reconnaissance de signes isolés : image -> points clés MediaPipe -> séquence -> GRU PyTorch -> mot + 3 alternatives
(exigences MOT-01 à MOT-06 du cahier des charges).

```mermaid
flowchart LR
  REC[enregistrement.cli] --> VID[(vidéos maison)]
  PUB[(parlr/lsf-data)] --> EXT
  VID --> EXT[extraction_lot<br/>MediaPipe Holistic]
  EXT --> NPZ[(data/points .npz)]
  NPZ --> TR[entrainement<br/>GRU + augmentation]
  TR --> MOD[(models/*.pt)]
  MOD --> MOT[moteur<br/>segmentation + inférence]
  MOT --> JSON[message JSON]
  MOT -.ZeroMQ PUB optionnel.-> TK[debug.interface_tk]
```

## Installation

Portable (CPU) ou PC fixe, Python 3.12 :

```bash
cd engine
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python -m pytest -q
```

Sur le PC fixe (RTX 4070), installer ensuite PyTorch avec CUDA (voir https://pytorch.org/get-started/locally/), par exemple :

```bash
uv pip install --python .venv/bin/python torch --index-url https://download.pytorch.org/whl/cu124
.venv/bin/python -c "import torch; print(torch.cuda.is_available())"   # doit afficher True
```

## Tests

Un seul dossier, `engine/tests/`, un fichier par module (`test_<module>.py`). Commande unique, depuis `engine/` :

```bash
.venv/bin/python -m pytest -q
```

| Thème | Fichiers |
|---|---|
| Enregistreur guidé | `test_clip`, `test_consignes`, `test_enregistrement`, `test_guide`, `test_guide_manuel`, `test_guide_session`, `test_historique`, `test_reference`, `test_seance`, `test_seance_manuel`, `test_source_zmq`, `test_suppression` |
| Points clés et segmentation | `test_keypoints`, `test_extraction_lot`, `test_pretraitement`, `test_segmentation` |
| Données et entraînement | `test_base_signes`, `test_dataset`, `test_synthese`, `test_vocabulaire`, `test_modele` |
| Moteur et sorties | `test_inference`, `test_moteur`, `test_publication`, `test_journal`, `test_debug` |

## 1. Enregistrer des exemples (MOT-05)

```bash
.venv/bin/python -m lsf_engine.enregistrement.cli --signeur s01 --source 0
```

- `--signeur` : code **anonyme** (s01, s02…), jamais un nom. Le programme demande le **consentement écrit** et refuse sans.
- `n` / `p` changent de signe, `ESPACE` : compte à rebours de 2 s puis 3 s de film, `q` quitte.
- Sortie : `data/enregistrements/videos/<signe>/<signeur>_NNN.mp4` et `meta.jsonl`. `data/` est ignoré par Git (données personnelles).
- Vocabulaire : `config/vocabulaire.json` (4 signes : bonjour, au revoir, ça va, merci ; modifiable sans toucher au code).

### Enregistreur guidé (recommandé)

Il filme tout seul une série d'exemples variés d'un mot : lentement, à vitesse normale, rapidement, en grand,
en petit, décalé à gauche ou à droite, plus près, plus loin, détendu, expressif (12 consignes qui se répètent).
Chaque exemple : lecture de la consigne et décompte de 3 s, **capture de 3 s qui s'arrête seule**, pause d'1 s.
Aucune touche à presser à la fin d'un geste (elle serait filmée) ; `q` dans la fenêtre n'agit que pendant une préparation.

```bash
# Terminal 1 (depuis la racine du dépôt) : l'acquisition suit et recadre le signeur. Seuil à 0 pour garder toutes les images.
set -a; . acquisition/.env; set +a
ACQ_ZMQ_ENDPOINT=tcp://127.0.0.1:5555 ACQ_DIFF_THRESHOLD=0 acquisition/.venv/bin/python -m acquisition

# Terminal 2 : l'enregistreur (PULL ZeroMQ, bind sur 5555)
cd engine
.venv/bin/python -m lsf_engine.enregistrement.guide_cli --signeur s01 --source zmq://tcp://127.0.0.1:5555 --points data/points --preparation 5 --demo ../../mainsage-data/lsf-demo
```

Mode manuel par défaut, touches dans la fenêtre : `Espace` lance l'exemple (le décompte ne démarre qu'après) puis garde le clip
à la relecture, `x` supprime le clip qu'on vient de filmer et refait le même exemple, `v` rejoue le geste de référence (`--demo`,
dépôt parlr cloné, démonstration locale seulement), `q` interrompt le mot. `--auto` enchaîne tout sans attendre.
Menu du terminal : numéro ou mot = enregistrer (un mot nouveau est cherché dans la base parlr avec `--demo`), `h` = historique (revoir ou supprimer un exemple, points clés compris), `s` = changer de signeur, Entrée = quitter. Sans `--signeur`, l'outil demande qui enregistre.
Pour effacer des essais ratés : `.venv/bin/python -m lsf_engine.enregistrement.nettoyage --signeur s01 [--mot bonjour] --points data/points`.

- Au menu : taper un **nouveau mot** (ajouté à `config/vocabulaire.json`) ou le **numéro d'un mot déjà enregistré** pour continuer ;
  l'outil reprend la série là où elle s'était arrêtée (`--cible`, 24 exemples par mot et par signeur par défaut, ~2 min 30).
- `--source 0` (webcam), un fichier ou une URL RTSP fonctionnent aussi ; dans ce cas, pas de suivi du signeur.
- Chaque clip garde sa consigne dans `meta.jsonl` (champ `consigne`). Avec `--points`, les points clés sont extraits après chaque mot
  et rangés avec les clips pour l'entraînement.
- Le consentement écrit est demandé au lancement et le signeur reste un code anonyme.

L'ancien enregistreur manuel (`lsf_engine.enregistrement.cli`) reste disponible.

## 2. Extraire les points clés (MOT-01)

```bash
.venv/bin/python -m lsf_engine.extraction_lot \
    --parlr ../../mainsage-data/lsf-demo \
    --enregistrements data/enregistrements \
    --sortie data/points
```

Un `.npz` par vidéo et un `manifeste.jsonl`. La commande reprend là où elle s'est arrêtée. `--complexite 0` utilise le modèle MediaPipe « lite » (plus rapide).
Le jeu `parlr/lsf-data` (une vidéo par signe, droits peu clairs) sert à la démonstration : ne pas le redistribuer.

## 3. Entraîner (sur le PC fixe)

Copier `data/points/` sur le PC fixe (ou refaire l'extraction), puis :

```bash
.venv/bin/python -m lsf_engine.entrainement \
    --points data/points \
    --signeurs-test s02 \
    --sortie models/lsf-0.3.0.pt
```

- `--signeurs-test` : codes des signeurs **jamais vus** à l'entraînement, utilisés pour mesurer le top 1 / top 3.
- `--test-par-mot K` : avec un seul vrai signeur, réserve les K dernières **vraies** répétitions de chaque signe au test.
- `--sans-synthetique` : ignore les signeurs synthétiques.

### Signeurs synthétiques (limite assumée)

Faute de jeu de données LSF avec plusieurs signeurs, `lsf_engine.synthese` fabrique des signeurs fictifs `synth01`, `synth02`… à partir des **points clés** des vrais enregistrements (proportions du corps, taille des mains, amplitude, vitesse, échelle, position, inclinaison, bruit ; miroir désactivé par défaut car il peut changer le sens d'un signe, option `--miroir-mots`).

```bash
.venv/bin/python -m lsf_engine.synthese --points data/points --signeurs 40 --graine 0   # 40 par défaut ; 0 = tout supprimer ; limité aux mots du vocabulaire
.venv/bin/python -m lsf_engine.entrainement --points data/points --test-par-mot 1 --sortie models/lsf-0.3.0.pt
```

- Chaque clip est marqué : nom `synthetique__…`, `origine: "synthetique"` et `synthetique: true` dans le manifeste, profil et graine dans `meta-synthese.jsonl`.
- Entraînement uniquement : `separer` et `evaluer` lèvent une `ConfigurationError` si le test contient du synthétique, et écartent de l'entraînement tout synthétique issu d'un clip de test.
- Reproductible : même graine, mêmes signeurs.
- Évaluation avec 3 vrais signeurs : `--validation-croisee` met chaque vrai signeur de côté à tour de rôle (entraînement sur les autres, plus leurs synthétiques sauf ceux qui en dérivent), écrit `<sortie>.validation-croisee.json`, puis entraîne le modèle final sur tout. Avec beaucoup de synthétique, baisse `--multiplicateur` (1 pour 40 signeurs).
- Choix et limites : voir [docs/signeurs-synthetiques.md](docs/signeurs-synthetiques.md).
  Avec un seul exemple public par signe, ce test doit venir de tes enregistrements : mesurer sur l'augmentation d'une vidéo d'entraînement serait trompeur.
- Le programme utilise CUDA s'il est disponible et écrit `models/lsf-0.3.0.pt` et `lsf-0.3.0.mesures.json`.
- Rapporter à l'équipe le top 1 / top 3 affiché à la fin ; copier le `.pt` sur le portable.

## 4. Lancer le moteur et le déboguer (MOT-02 à MOT-04, MOT-06)

```bash
# Terminal 1 : le moteur lit une vidéo (ou --video 0 pour la webcam) et publie le flux de débogage
.venv/bin/python -m lsf_engine.moteur --modele models/lsf-0.3.0.pt --video demo.mp4 --debug tcp://127.0.0.1:5556

# Terminal 2 : l'interface Tkinter (squelette, probabilités, pause, pas à pas)
.venv/bin/python -m lsf_engine.debug.interface_tk --adresse tcp://127.0.0.1:5556
```

Le moteur écrit un message JSON par geste (format du cahier des charges). Sous le seuil de confiance (`--seuil`, 0,5 par défaut),
il renvoie « signe non reconnu » avec les candidats. Le flux de débogage est désactivé sans `--debug`.

## Limites connues

- Un geste = au moins un poignet levé au-dessus du bas du buste ; il se termine quand les deux mains reviennent au repos.
- Le vocabulaire est provisoire. Les signes sans exemple n'ont aucune chance d'être reconnus.
- Le modèle de la v0.3.0 est un premier jalon : sa précision se mesure avec les enregistrements de test, pas sur le jeu public.

## 5. Relier l'acquisition et le backend

```bash
.venv/bin/python -m lsf_engine.moteur --modele models/lsf-0.3.0.pt \
    --zmq tcp://127.0.0.1:5555 --backend http://127.0.0.1:8000/api/recognitions
```

- `--zmq` : le moteur reçoit les images de l'acquisition (PULL, bind) avec leur numéro et leur horodatage.
- `--backend` : chaque message JSON est aussi posté au backend ; un échec d'envoi est journalisé sans arrêter le moteur.
- Le message porte `frame_timestamp` (ISO UTC) : l'horodatage de l'image où le geste se termine, pour la synchronisation avec la vidéo (WEB-02). Absent quand la source n'horodate pas (fichier vidéo).
