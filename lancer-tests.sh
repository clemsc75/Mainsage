#!/usr/bin/env bash
# Lance toutes les suites de tests du dépôt, une par bloc, puis affiche un résumé.
# Usage : ./lancer-tests.sh            (tout)
#         ./lancer-tests.sh acquisition (un seul bloc : acquisition, faux-serveur, point-acces, front)
# Prérequis : pytest (et les dépendances du bloc), bash ; node 20+ pour les tests du front.
set -u
RACINE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
CIBLE=${1:-}
PYTHON=${PYTHON:-python3}
[[ -x $RACINE/.venv/bin/python ]] && PYTHON=$RACINE/.venv/bin/python

declare -a RESUME
echecs=0

lancer() {  # lancer <nom> <dossier> <commande...>
    local nom=$1 dossier=$2; shift 2
    [[ -z $CIBLE || $CIBLE == "$nom" ]] || return 0
    echo "=== $nom ==="
    if (cd "$RACINE/$dossier" && "$@"); then
        RESUME+=("OK      $nom")
    else
        RESUME+=("ÉCHEC   $nom"); echecs=$((echecs + 1))
    fi
}

lancer acquisition  acquisition  "$PYTHON" -m pytest -q
lancer faux-serveur fake-server  "$PYTHON" -m pytest -q
lancer point-acces  tools/wansview-hotspot bash tests/run-tests.sh
lancer front        frontend     node --test

echo; echo "=== Résumé ==="
printf '%s\n' "${RESUME[@]}"
exit $((echecs > 0))
