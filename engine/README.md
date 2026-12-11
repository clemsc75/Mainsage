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

## 1. Enregistrer des exemples (MOT-05)

```bash
.venv/bin/python -m lsf_engine.enregistrement.cli --signeur s01 --source 0
```

- `--signeur` : code **anonyme** (s01, s02…), jamais un nom. Le programme demande le **consentement écrit** et refuse sans.
- `n` / `p` changent de signe, `ESPACE` : compte à rebours de 2 s puis 3 s de film, `q` quitte.
- Sortie : `data/enregistrements/videos/<signe>/<signeur>_NNN.mp4` et `meta.jsonl`. `data/` est ignoré par Git (données personnelles).
- Vocabulaire : `config/vocabulaire.json` (liste provisoire, modifiable sans toucher au code).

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
  Avec un seul exemple public par signe, ce test doit venir de tes enregistrements : mesurer sur l'augmentation d'une vidéo d'entraînement serait trompeur.
- Le programme utilise CUDA s'il est disponible et écrit `models/lsf-0.3.0.pt` et `lsf-0.3.0.mesures.json`.
- Rapporter à Clément le top 1 / top 3 affiché à la fin ; copier le `.pt` sur le portable.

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
