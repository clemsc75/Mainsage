# Interface web

Page statique (HTML, CSS, JavaScript) qui affiche la vidéo de la caméra et la traduction en direct. Elle parle au backend (ou au faux serveur) par REST et WebSocket, sur l'adresse de l'hôte, port 8000.

| Fichier | Rôle |
|---|---|
| `index.html` | Structure de la page |
| `style.css` | Mise en forme |
| `script.js` | Vidéo, WebSocket, affichage des traductions |
| `utils.js` | Fonctions pures (adresses, lecture des messages, délai de reconnexion) |
| `tests/` | Tests de `utils.js` |

Tests : `node --test` depuis ce dossier, ou `./lancer-tests.sh front` depuis la racine.
