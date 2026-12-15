# mainsage_logs : logs centralisés

Module partagé, bibliothèque standard uniquement. Chaque programme appelle une fois
`configurer("<source>")` au démarrage ; tous les `logging.getLogger(...)` existants
écrivent alors, en plus de la console, dans `<dossier>/<source>.jsonl`.

```python
from mainsage_logs import configurer
configurer("acquisition")
```

## Où sont les logs

- Variable `MAINSAGE_LOG_DIR` ; sinon `mainsage-logs/` à côté du dépôt (commun à tous les worktrees).
- Un fichier par source (`acquisition`, `moteur`, `enregistreur`, `backend`, `client-terminal`, `outils`...).
- Rotation : 5 Mo par fichier, 3 sauvegardes (`MAINSAGE_LOG_MAX_OCTETS` pour changer).
- `MAINSAGE_LOG_LEVEL` fixe le niveau (INFO par défaut).
- Une ligne = un objet JSON : `t` (UTC), `source`, `niveau`, `logger`, `msg`, et `exc` pour une exception.
  Les exceptions qui terminent le programme sont aussi journalisées (niveau CRITICAL).

## Collecteur (conteneur `logs` du Compose)

Avec `MAINSAGE_LOG_URL=http://localhost:9880/logs`, les programmes envoient leurs lignes au collecteur
(`python -m mainsage_logs.collecteur`, port 9880, variable `MAINSAGE_LOG_PORT`) qui les range dans le même
dossier. Si le collecteur est absent, lent ou en erreur, la ligne est écrite dans le fichier local
(le collecteur n'est plus essayé pendant 15 s) : aucun log n'est perdu et le programme n'est jamais bloqué.

## Lire les logs

```bash
python -m mainsage_logs               # 50 dernières lignes, toutes sources mélangées par date
python -m mainsage_logs -n 200 --niveau WARNING
python -m mainsage_logs --source moteur -f   # suit une source en continu
```

## Confidentialité

Les URL `rtsp://utilisateur:motdepasse@hôte` deviennent `rtsp://***@hôte` ; les valeurs de
`password`, `token`, `secret`, `api_key` et les en-têtes `Bearer`/`Basic` sont masqués avant
écriture (console comprise). Ne journalisez pas de données personnelles (images, noms) par ailleurs.

## Tests

```bash
cd mainsage_logs && python -m pytest -q
```
