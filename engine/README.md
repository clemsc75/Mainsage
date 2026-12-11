# Moteur LSF (jalon 0.3.0)

Reconnaissance de signes isolés : vidéo -> points clés MediaPipe -> GRU PyTorch -> mot + 3 alternatives.

## Installation (portable ou PC fixe)

```bash
cd engine
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python -m pytest -q
```

Sur le PC fixe (RTX 4070), installer PyTorch avec CUDA en suivant https://pytorch.org/get-started/locally/.

## Enregistrer des exemples (MOT-05)

```bash
.venv/bin/python -m lsf_engine.enregistrement.cli --signeur s01 --source 0
```

- `--signeur` : code **anonyme** (s01, s02…), jamais un nom.
- Le programme demande la confirmation du **consentement écrit** de la personne filmée.
- Touches : `n` / `p` changent de signe, `ESPACE` lance un compte à rebours de 2 s puis filme 3 s, `q` quitte.
- Sortie : `data/enregistrements/videos/<signe>/<signeur>_NNN.mp4` et `data/enregistrements/meta.jsonl`.
- Le dossier `data/` est ignoré par Git : ces vidéos sont des données personnelles, ne jamais les pousser.

Le vocabulaire se règle dans `config/vocabulaire.json` (liste provisoire, modifiable sans toucher au code).
